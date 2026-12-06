# Ir-remote Database

Base de données IR (infrarouge) assemblée à partir de sources publiques librement
redistribuables, destinée à être consommée par l'application
[Ir-remote](https://github.com/Marc-NUNES-FR/Ir-remote).

## Source

- [Lucaslhm/Flipper-IRDB](https://github.com/Lucaslhm/Flipper-IRDB) — licence **CC0-1.0** (domaine public), ce qui autorise la redistribution ici.

> IRDB (`probonopd/irdb`) n'est pas inclus : aucun fichier de licence ne définit
> les droits de redistribution.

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
  "remote_count": 3,
  "code_count": 87,
  "remotes": {
    "Samsung_BN59": {
      "file": "TVs/Samsung/Samsung_BN59.ir",
      "code_count": 29,
      "codes": [
        { "name": "Power", "type": "parsed", "protocol": "NEC", "address": "07070000", "command": "02000000" },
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
