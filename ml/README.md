# Entraînement PredictGuard

`train.py` est le point d'entrée reproductible pour réentraîner le pipeline
Random Forest actuellement décrit dans le notebook. Il conserve les six
variables de l'API, la séparation stratifiée `80/20`, la graine `42`, les
paramètres du Random Forest du notebook et le seuil `0.3`.

Depuis la racine du dépôt, avec les dépendances de `backend/requirements.txt`
installées :

```powershell
python -m ml.train
```

Le script lit `data/raw/ai4i2020.csv` et crée un nouveau répertoire immuable
sous `artifacts/versions/`. Il enregistre le modèle, le seuil et un manifeste
JSON contenant la provenance (empreinte SHA-256 du jeu de données), les
paramètres, les versions des bibliothèques, les métriques train/validation/test
et les empreintes des artefacts.

Le seuil et les hyperparamètres de production ne sont pas modifiés. Les
artefacts actifs à la racine de `artifacts/` ne sont pas remplacés. Promouvoir
une version dans l'API reste une décision séparée, après comparaison de ses
métriques et vérification de sa compatibilité SHAP.

Le notebook reste utile pour l'exploration et les visualisations. Il ne doit
pas être considéré comme la seule source d'artefacts reproductibles : ses
cellules de sauvegarde écrivent dans le répertoire courant, tandis que l'API
charge les fichiers sous `artifacts/`.

## Suivi et limites

Le manifeste et les répertoires versionnés fournissent une traçabilité légère
sans service supplémentaire. MLflow et DVC restent des options bonus : le jeu
de données est déjà versionné dans Git et le projet n'a pas besoin d'un serveur
MLflow pour reproduire ce pipeline académique. Le suivi du drift de données
n'est pas inclus ici; il nécessite une baseline documentée et une stratégie de
collecte/alerte qui respecte les ressources de la VM Azure.
