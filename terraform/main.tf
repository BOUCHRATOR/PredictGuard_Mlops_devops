
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.35"
    }
  }
}

variable "kubeconfig_path" {
  description = "Optional path to the kubeconfig used for this cluster. If null, the Kubernetes provider uses its default configuration."
  type        = string
  default     = null
  nullable    = true
}

provider "kubernetes" {
  config_path = var.kubeconfig_path
}

# 1. Namespace
resource "kubernetes_namespace_v1" "predictguard" {
  metadata {
    name = "predictguard"
  }
}

# 2. Persistent Volume Claim - MariaDB
resource "kubernetes_persistent_volume_claim_v1" "mariadb" {
  metadata {
    name      = "mariadb-pvc"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    access_modes = ["ReadWriteOnce"]

    resources {
      requests = {
        storage = "2Gi"
      }
    }
  }
}

# 3. MariaDB Service
resource "kubernetes_service_v1" "mariadb" {
  metadata {
    name      = "mariadb"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    selector = {
      app = "mariadb"
    }

    port {
      port        = 3306
      target_port = 3306
      protocol    = "TCP"
    }

    type = "ClusterIP"
  }

  wait_for_load_balancer = false
}

# 4. Backend Service
resource "kubernetes_service_v1" "backend" {
  metadata {
    name      = "backend"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    selector = {
      app = "backend"
    }

    port {
      port        = 8000
      target_port = 8000
      protocol    = "TCP"
    }

    type = "ClusterIP"
  }

  wait_for_load_balancer = false
}

# 5. Frontend Service
resource "kubernetes_service_v1" "frontend" {
  metadata {
    name      = "frontend"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    selector = {
      app = "frontend"
    }

    port {
      port        = 80
      target_port = 8080
      protocol    = "TCP"
    }

    type = "ClusterIP"
  }

  wait_for_load_balancer = false
}

# 6. MariaDB Deployment
resource "kubernetes_deployment_v1" "mariadb" {
  metadata {
    name      = "mariadb"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    replicas = 1

    strategy {
      type = "Recreate"
    }

    selector {
      match_labels = {
        app = "mariadb"
      }
    }

    template {
      metadata {
        labels = {
          app = "mariadb"
        }
      }

      spec {
        automount_service_account_token = false
        enable_service_links            = false

        container {
          name  = "mariadb"
          image = "mariadb:10.4"

          port {
            container_port = 3306
          }

          resources {
            requests = {
              cpu    = "250m"
              memory = "256Mi"
            }
            limits = {
              cpu    = "1"
              memory = "1Gi"
            }
          }

          env {
            name = "MARIADB_DATABASE"

            value_from {
              secret_key_ref {
                name = "predictguard-db-secret"
                key  = "MARIADB_DATABASE"
              }
            }
          }

          env {
            name = "MARIADB_USER"

            value_from {
              secret_key_ref {
                name = "predictguard-db-secret"
                key  = "MARIADB_USER"
              }
            }
          }

          env {
            name = "MARIADB_PASSWORD"

            value_from {
              secret_key_ref {
                name = "predictguard-db-secret"
                key  = "MARIADB_PASSWORD"
              }
            }
          }

          env {
            name = "MARIADB_ROOT_PASSWORD"

            value_from {
              secret_key_ref {
                name = "predictguard-db-secret"
                key  = "MARIADB_ROOT_PASSWORD"
              }
            }
          }

          volume_mount {
            name       = "mariadb-storage"
            mount_path = "/var/lib/mysql"
          }

          readiness_probe {
            exec {
              command = [
                "healthcheck.sh",
                "--connect",
                "--innodb_initialized",
              ]
            }

            initial_delay_seconds = 30
            period_seconds        = 10
            timeout_seconds       = 5
            failure_threshold     = 6
          }

          liveness_probe {
            exec {
              command = [
                "healthcheck.sh",
                "--connect",
                "--innodb_initialized",
              ]
            }

            initial_delay_seconds = 60
            period_seconds        = 20
            timeout_seconds       = 5
            failure_threshold     = 6
          }
        }

        volume {
          name = "mariadb-storage"

          persistent_volume_claim {
            claim_name = "mariadb-pvc"
          }
        }
      }
    }
  }

  wait_for_rollout = false
}

# 7. Backend Deployment
resource "kubernetes_deployment_v1" "backend" {
  metadata {
    name      = "backend"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    replicas = 1

    selector {
      match_labels = {
        app = "backend"
      }
    }

    template {
      metadata {
        labels = {
          app = "backend"
        }
      }

      spec {
        automount_service_account_token = false
        enable_service_links            = false

        container {
          name              = "backend"
          image             = "bouchrator/predictguard-backend:dae5b5f1a962ffaa93d0a458568f8df712c5d403"
          image_pull_policy = "IfNotPresent"

          port {
            container_port = 8000
          }

          resources {
            requests = {
              cpu    = "250m"
              memory = "512Mi"
            }
            limits = {
              cpu    = "1"
              memory = "1Gi"
            }
          }

          env {
            name = "DATABASE_URL"

            value_from {
              secret_key_ref {
                name = "predictguard-db-secret"
                key  = "DATABASE_URL"
              }
            }
          }

          readiness_probe {
            http_get {
              path = "/health"
              port = 8000
            }

            initial_delay_seconds = 20
            period_seconds        = 10
          }

          liveness_probe {
            http_get {
              path = "/health"
              port = 8000
            }

            initial_delay_seconds = 30
            period_seconds        = 20
          }
        }
      }
    }
  }

  wait_for_rollout = false

  # CI/CD publishes and sets immutable SHA tags; Terraform owns the workload
  # configuration but deliberately does not roll image tags back to an old SHA.
  lifecycle {
    ignore_changes = [
      spec[0].template[0].spec[0].container[0].image,
    ]
  }
}

# 8. Frontend Deployment
resource "kubernetes_deployment_v1" "frontend" {
  metadata {
    name      = "frontend"
    namespace = kubernetes_namespace_v1.predictguard.metadata[0].name
  }

  spec {
    replicas = 1

    selector {
      match_labels = {
        app = "frontend"
      }
    }

    template {
      metadata {
        labels = {
          app = "frontend"
        }
      }

      spec {
        automount_service_account_token = false
        enable_service_links            = false

        container {
          name              = "frontend"
          image             = "bouchrator/predictguard-frontend:dae5b5f1a962ffaa93d0a458568f8df712c5d403"
          image_pull_policy = "IfNotPresent"

          port {
            container_port = 8080
          }

          resources {
            requests = {
              cpu    = "50m"
              memory = "64Mi"
            }
            limits = {
              cpu    = "250m"
              memory = "128Mi"
            }
          }

          readiness_probe {
            http_get {
              path = "/"
              port = 8080
            }

            initial_delay_seconds = 5
            period_seconds        = 10
            timeout_seconds       = 2
            failure_threshold     = 3
          }

          liveness_probe {
            http_get {
              path = "/"
              port = 8080
            }

            initial_delay_seconds = 10
            period_seconds        = 20
            timeout_seconds       = 2
            failure_threshold     = 3
          }
        }
      }
    }
  }

  wait_for_rollout = false

  # CI/CD publishes and sets immutable SHA tags; Terraform owns the workload
  # configuration but deliberately does not roll image tags back to an old SHA.
  lifecycle {
    ignore_changes = [
      spec[0].template[0].spec[0].container[0].image,
    ]
  }
}

