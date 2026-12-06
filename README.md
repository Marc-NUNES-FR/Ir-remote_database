# Ir-remote Database

Base de données IR (infrarouge) assemblée à partir de sources publiques, destinée à
être consommée par l'application [Ir-remote](https://github.com/Marc-NUNES-FR/Ir-remote).

## Sources

| Source | Licence | Redistribution |
|---|---|---|
| [Lucaslhm/Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB) | **CC0-1.0** (domaine public) | Libre |
| [probonopd/irdb](https://github.com/probonopd/irdb) | Licence permission spéciale ([LICENSE.md](https://github.com/probonopd/irdb/blob/master/LICENSE.md)) | Autorisée sous conditions (voir ci-dessous) |

> **Notice obligatoire (licence irdb)** — Ce dépôt contient des données dérivées d'irdb :
> `Contains/accesses irdb by Simon Peter and contributors, used under permission.
> For licensing details and for information on how to contribute to the database, see
> https://github.com/probonopd/irdb` (également dans le fichier [NOTICE](NOTICE) et
> dans `database/index.json`).
>
> Conditions de la licence irdb : 1) informer le projet irdb du produit **avant
> utilisation** via une issue sur https://github.com/probonopd/irdb/issues ; 2) inclure
> la notice ci-dessus dans le produit ; 3) fournir gratuitement jusqu'à trois
> copies/unités entièrement licenciées du produit à l'équipe irdb (frais de port
> inclus) sur demande.

## Format assemblé

```
database/
  index.json                     # index global : métadonnées, sources, statistiques
  <Type_appareil>/<Marque>.json  # toutes les télécommandes d'une marque pour un type
```

Chaque fichier `<Type>/<Marque>.json` :

```json
{
  "device_type": "TVs",
  "brand": "Samsung",
  "remote_count": 58,
  "code_count": 1749,
  "remotes": {
    "flipper-irdb:Samsung": {
      "source": "flipper-irdb",
      "file": "TVs/Samsung/Samsung.ir",
      "code_count": 27,
      "codes": [
        { "name": "Power", "type": "parsed", "protocol": "Samsung32", "address": "07000000", "command": "02000000" },
        { "name": "BtnX", "type": "raw", "frequency": 38000, "duty_cycle": 0.33, "data": [900, 800, 1200] }
      ]
    },
    "irdb:0,0": {
      "source": "irdb",
      "file": "codes/Samsung/TV/0,0.csv",
      "code_count": 32,
      "codes": [
        { "name": "KEY_POWER", "type": "parsed", "protocol": "NEC", "device": 0, "subdevice": -1, "function": 2 }
      ]
    }
  }
}
```

- `source` indique l'origine de chaque télécommande (`flipper-irdb` ou `irdb`).
- Codes **Flipper-IRDB** :
  - `type: parsed` → `protocol`, `address`, `command` (hex compact, ordre d'octets du fichier source Flipper).
  - `type: raw` → signal brut : `frequency` (Hz), `duty_cycle`, `data` (durées en µs, alternance ON/OFF).
- Codes **irdb** : `type: parsed` → `protocol`, `device`, `subdevice`, `function` (entiers décimaux, format natif irdb).
- Les types d'appareils irdb sont mappés sur la taxonomie Flipper (alias dans
  `scripts/assemble.py`, ex. `TV` → `TVs`, `DVD Player` → `DVD_Players`) ; les types non
  reconnus sont rangés dans `Miscellaneous` avec leur catégorie d'origine conservée
  dans le champ `category`.

## Assembler / mettre à jour

```bash
python3 scripts/assemble.py                 # clone les sources et régénère database/
python3 scripts/assemble.py --src irdb=/chemin/irdb --src flipper-irdb=/chemin/Flipper-IRDB
```

Un workflow GitHub Actions (`assemble-database.yml`) régénère la base chaque mois
et à la demande (`workflow_dispatch`), et commite les changements sur `main`.

## Statistiques

Voir [database/index.json](database/index.json) pour les compteurs détaillés
(types d'appareils, marques, télécommandes, codes, par source).
