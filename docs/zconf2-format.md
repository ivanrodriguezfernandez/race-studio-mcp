# Race Studio 3 configuration format (`.zconf2`)

Notes inferred by analyzing a real configuration (RS3 3.83.20, MXS 1.2 Strada).
Anything marked **unverified** is a reasonable hypothesis still to be confirmed in RS3.

## Container

A `.zconf2` is a **ZIP** file. Inside:

```
cfg_<date>/
  <name>.aimcfg                        main configuration (XML)
  devices/<device>_<date>/
    dev_<date>.aimdev2                 list of the device's features (XML)
    expansions/                        connected expansions
    features/<Feature>_<date>/
      *.xml                            editable feature definition (XML)
      *.cff                            compiled version transmitted to the dash
      ...                              images, fonts, binaries
to_copy_in_app_root_folder/            user resources (icons) to copy into the RS3 install
```

Inside the RS3 installation the same folder lives under `user/cfgs/cfg_<date>/`, which is why the paths
stored in the XML files start with `user/cfgs/`.

## XML pattern

Every XML file uses the same generic schema:

```xml
<e c="Class" i="id">
  <p n="Property">value</p>
  <e c="Child">...</e>
</e>
```

Class and property names are in Italian (`Canale` = channel, `Elenco` = list, `Soglia` = threshold,
`Abilitato` = enabled...).

Each feature has `lkn`, `lku`, `nlc` properties in its `GConfParam` (**unverified**: they look like a signature
or checksum; we need to see whether RS3 validates them when importing an edited XML).

## Features (`.aimdev2`)

| TypeCode | Feature | Content | Readable |
|---|---|---|---|
| 1 | Channels | logger inputs (GPS, analog, battery) | yes |
| 5 | MathChannels | computed channels | yes |
| 6 | Triggered LEDs | LED alarms | yes |
| 8 | Triggered Msgs | text alarms | yes |
| 9 | Triggered PopupMsgs | popup alarms | yes |
| 10 | ShiftLights | shift lights | yes |
| 12 / 14 | CAN2 / CAN1 Stream | ECU protocol / CAN sensors | **no** (encrypted `.xc1`) |
| 16 | Triggered Display Measures | on-screen value color changes | yes |
| 20 / 21 | CAN Output1 / 2 | frames transmitted by the dash | yes |
| 22 | ParametersNoRec | general parameters (lap detection) | yes |
| 25 | Overlay2 | display pages and widgets | yes |

`Canale.ChTipoFeatCont` in the `.aimcfg` matches the `TypeCode` of the feature the channel comes from.

## Channels (`.aimcfg` → `ChannelsList/Canale`)

The `.aimcfg` holds the full channel list (201 in the sample) with:
- `LongName`, `ShortName`, `CHID`, `CfgChId` (internal id)
- `SENS`: sensor, unit (`UIB`), range
- `CANP` (CAN channels): `CID` frame id, `sBit` start bit, `bLen` length in bits
- Math channels: `RelazMultiStato` (conditions) or `MathOpDesc` (formula)

Even though the ECU protocol is encrypted, its channels (name, CAN id, bits) can be read here.

## Math channels

### Formulas (`MathOpDesc`)
A list of `MathOpItem` in **reverse Polish notation**:
- `MathOpItemType=2`: channel (`MathOpItemMisura`)
- `MathOpItemType=3`: constant (`MathOpItemCostante`)
- `MathOpItemType=1`: operator (`MathOpItemOperaz`): `5` = `+`, `7` = `*` (verified); others not yet identified

Example: `ECU_ANALOG2, 0.0025, *, -1.25, +` → `Oil_Press = ECU_ANALOG2 * 0.0025 - 1.25`.

### Conditions (`RelazMultiStato`)
A tree of relations:
- `RelazOperator`: `1` = AND, `2` = OR
- `CondizBool`: a condition on `CondCanale` with `CondCodeOp`: `1` = `>`, `2` = `<`, `6` = between (`CondSoglia1`, `CondSoglia2`), `5` = equals text
- `CondTimeOn`: seconds the condition must hold; `CondTimeOff`: seconds it stays active after clearing
- `CondAlwaysTrue`: an "always" condition
- `Formula`: the same condition in compiled form (`g` = channel, `c` = constant, `o40` `>`, `o42` `<`, `o30` AND, `o58` time filter)

Output states live in `MapDatiSingleStatus/DatiSingleStatus` (`StatusKey` ↔ the relation's `MapKeyRelaz`).
With `IsTrueMS=1` the channel is multistate (**unverified**: the last matching condition wins).

Thresholds are in the channel's internal units (e.g. `Ext_Battery` in mV).

## Alarms

Each alarm references the math channel that triggers it by name (`MCDescr`) and id (`MCIdf`):
- `LedAlarm`: `LEDNum`, `LEDColor`, `LEDVisMode` (**unverified**: 0 steady, 1/2 blinking)
- `TextAlarm` / `PopupTextAlarm`: `AlarmText`, colors, duration
- `ClrMeasAlarm`: colors the `ClrMeasChName` channel on screen

Colors are Windows `COLORREF` values in decimal (`0x00BBGGRR`): `255` = red, `65280` = green.

## CAN Output

`MetaCanale/ElencoCanaliMetaCanale/Canale/CANP`: `CID` (frame id), `DLC`, `sBit`, `bLen`, `IdAdrLen` (11 or 29
bits), `CFlg` (**unverified**: byte order or signedness flags). `BusConfiguration.bitrate` and `R120abil`
(120 Ω termination).

## `.cff` files (compiled)

ASCII text with nestable blocks:

```
<hTAGnnnnnnnnnna>      header: 4-character TAG + body length (10 digits)
key=value|             body (or child blocks)
<TAGcccccc>            footer: sum of the body bytes modulo 65536 (6 digits)
```

Verified: every checksum in the sample matches (`check_cff`). Hypothesis for the editing phase: if RS3
regenerates the `.cff` files from the XML on open or transmit, editing the XML is enough; otherwise
`rs3mcp.cff.build` can regenerate them.
