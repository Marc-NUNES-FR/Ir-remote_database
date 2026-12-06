# Ir-remote Database

Base de données IR (infrarouge) assemblée à partir de sources publiques librement
redistribuables, destinée à être consommée par l'application
[Ir-remote](https://github.com/Marc-NUNES-FR/Ir-remote).

## Source

- [Lucaslhm/Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB) — licence **CC0-1.0** (domaine public, commits ≥ [`2319685`](https://github.com/Lucaslhm/Flipper-IRDB/commit/2319685f2cbf0cd3f809609622cade14d24fb819)), ce qui autorise la redistribution ici.

> Le dossier `_Converted_` de Flipper-IRDB (conversions depuis d'autres formats, dont
> irdb — voir [probonopd/irdb#265](https://github.com/probonopd/irdb/issues/265)) est
> **exclu** de l'assemblage : il n'est pas couvert par la CC0 du dépôt et son inclusion
> imposerait les termes de la licence irdb.

## Format assemblé

```
database/
  index.json                     # index global : métadonnées, source, statistiques
  <Type_appareil>/<Marque>.json  # toutes les télécommandes d'une marque pour un type
```

Chaque fichier `<Type>/<Marque>.json` :

```json
{
  "device_type": "TVs",
  "brand": "Samsung",
  "remote_count": 57,
  "code_count": 1725,
  "remotes": {
    "Samsung_BN59": {
      "file": "TVs/Samsung/Samsung_BN59.ir",
      "code_count": 29,
      "codes": [
        { "name": "Power", "type": "parsed", "protocol": "Samsung32", "address": "07000000", "command": "02000000" },
        { "name": "BtnX", "type": "raw", "frequency": 38000, "duty_cycle": 0.33, "data": [900, 800, 1200] }
      ]
    }
  }
}
```

- `type: parsed` → `protocol`, `address`, `command` en hexadécimal compact (octets dans l'ordre du fichier source Flipper).
- `type: raw` → signal brut : `frequency` (Hz), `duty_cycle`, `data` (durées en µs, alternance ON/OFF).

## Assembler / mettre à jour

```bash
python3 scripts/assemble.py                 # clone la source et régénère database/
python3 scripts/assemble.py --src /chemin/Flipper-IRDB
```

Un workflow GitHub Actions (`assemble-database.yml`) régénère la base chaque mois
et à la demande (`workflow_dispatch`), et commite les changements sur `main`.

## Statistiques

Voir [database/index.json](database/index.json) pour les compteurs détaillés
(types d'appareils, marques, télécommandes, codes).
