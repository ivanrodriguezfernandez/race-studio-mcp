# Race Studio 3 configuration format (`.zconf2`)

Notes inferred by analyzing a real configuration (RS3 3.83.20, MXS 1.2 Strada), then checked by importing it
into Race Studio 3.85.18 and comparing every tab with what this project reports (**verified in RS3** below).
Anything marked **unverified** is a reasonable hypothesis still to be confirmed.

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
- `LongName` (Race Studio 3 shows it with spaces), `ShortName`, `CHID`, `CfgChId` (internal id)
- `LabelLongName`: custom label shown on the dash when it differs, e.g. `ECU_ECT` labelled "H2O TEMP"
- `UIV`: display unit (rpm, km/h, C, %, mV...) (**verified in RS3**; `SENS.UIB` is not the display unit)
- `IuS`: sampling period in µs, so 1,000,000 / `IuS` = Hz; `4294967295` = event driven, "auto (event)"
  (**verified in RS3**)
- `ChAbil`: enabled (RPM and FuelUsed are unticked in RS3 and have `ChAbil=0`)
- `SENS`: sensor, range
- `CANP` (CAN channels): `CID` frame id, `sBit` start bit, `bLen` length in bits
- Math channels: `RelazMultiStato` (conditions) or `MathOpDesc` (formula)

Even though the ECU protocol is encrypted, its channels (name, CAN id, bits) can be read here. The protocol
name itself only exists inside the encrypted `.xc1`: Race Studio 3 shows "HONDATA - KPRO4_CAN (ver. 02.00.03)
500 Kbit/sec" (ECU Stream) and "CANART - TPMS 12 ruedas 1 Mbit/sec" (CAN2 Stream) for the sample.

Race Studio 3's "Channels" tab lists one row per meta-channel of `channels.ch.xml` (10 physical inputs plus
virtual groups such as GPS); the other channels of a group are not listed. Its "Total channels: 195" does not
match any simple count of the `.aimcfg` flags (201 channels, 193 enabled, 169 logged) (**unexplained**).

## Math channels

Every computed channel is stored the same way, but Race Studio 3 shows them in different places
(**verified in RS3**):

| Kind | Stored as | Race Studio 3 |
|---|---|---|
| Formula | `MathOpDesc` | "Math Channels" tab |
| Condition | `RelazMultiStato`, `IsTrueMS=0` | inside the alarm that uses it ("Shift Lights and Alarms") |
| Multistate | `RelazMultiStato`, `IsTrueMS=1` | "Icons Manager" (one icon image per state) |

The "Status Variables" tab (user-defined status variables) is empty for the sample.

### Formulas (`MathOpDesc`)
A list of `MathOpItem` in **reverse Polish notation**:
- `MathOpItemType=2`: channel (`MathOpItemMisura`)
- `MathOpItemType=3`: constant (`MathOpItemCostante`)
- `MathOpItemType=1`: operator (`MathOpItemOperaz`): `5` = `+`, `7` = `*` (verified); others not yet identified

Example: `ECU_ANALOG2, 0.0025, *, -1.25, +` → `Oil_Press = ECU_ANALOG2 * 0.0025 - 1.25`
(Race Studio 3: "Linear Correction", multiplier 0.0025, offset -1.25 (**verified in RS3**)).

**Race Studio 3's editor only understands `CH * a + b`.** The sample's `Oil_Temp` and `Fuel_L` are 7th and 5th
degree polynomials (thermistor and fuel tank curves). The compiled formula sent to the dash (`mchs.cff`,
`forml=c-0.819307;g...;c0.001;o7;o7;c12.7987;o5;...`) is the full polynomial, but the editor shows them as
"Linear Correction" with the first two coefficients (multiplier -0.81930, offset 0.001). Opening one of them and
saving from the editor would most likely replace the polynomial. `get_math_channels` adds a `warning` to them.

### Conditions (`RelazMultiStato`)
A tree of relations:
- `RelazOperator`: `1` = AND, `2` = OR
- `CondizBool`: a condition on `CondCanale` with `CondCodeOp`: `1` = `>`, `2` = `<`, `6` = between (`CondSoglia1`, `CondSoglia2`), `5` = equals text
- `CondTimeOn`: seconds the condition must hold; `CondTimeOff`: seconds it stays active after clearing
- `CondAlwaysTrue`: an "always" condition
- `Formula`: the same condition in compiled form (`g` = channel, `c` = constant, `o40` `>`, `o42` `<`, `o30` AND, `o58` time filter)

Output states live in `MapDatiSingleStatus/DatiSingleStatus` (`StatusKey` ↔ the relation's `MapKeyRelaz`).

With `IsTrueMS=1` the channel is multistate. The first relation is the fallback (`CondAlwaysTrue`: its value;
`CondAlwaysFalse`: no image, "Else Show" empty in RS3), and among the others **the first whose condition holds
wins**. Verified two ways: Race Studio 3's icon editor lists the states in that order under a "priority" arrow
pointing up, and the compiled formula lists the same pairs in reverse order before operator `o61`
(`c0;c0; <between> ;c1; <below> ;c2; <above> ;c3;nop4;o61` for `Alternator_St`), i.e. last-true-wins there.

Thresholds are in the channel's internal units, which may differ from its display unit: `Ext_Battery`
conditions compare against `12900` (mV) while Race Studio 3 shows 12.9 V. No field found that tells the scale.

## Alarms

Each alarm references the math channel that triggers it by name (`MCDescr`) and id (`MCIdf`). Race Studio 3
shows one alarm per condition with all its actions, ordered by `AlarmPriority` (highest first) (**verified in RS3**):
- `LedAlarm`: `LEDNum`, `LEDColor`, `LEDVisMode`: `0` continuously, `1` slow blinking, `2` fast blinking
  (**verified in RS3**)
- `TextAlarm` / `PopupTextAlarm`: `AlarmText`, colors, popup duration ("Popup Message timed ... for 5 sec")
- `ClrMeasAlarm`: colors the `ClrMeasChName` value on screen ("Display Measure")

Colors are Windows `COLORREF` values in decimal (`0x00BBGGRR`): `255` = red, `65280` = green.

## CAN Output

`MetaCanale/ElencoCanaliMetaCanale/Canale/CANP`: `CID` (frame id), `DLC`, `sBit`, `bLen`, `IdAdrLen` (11 or 29
bits), `CFlg`. `BusConfiguration.bitrate` and `R120abil` (120 Ω termination). (**verified in RS3**:)
- `CFlg=0` is shown as "HL" (big-endian). For those signals `sBit` is the bit of the least significant byte,
  i.e. the last one: Latitude `sBit=24, bLen=32` occupies bytes 0-3, Longitude `sBit=56, bLen=32` bytes 4-7.
  Other `CFlg` values are not present in the sample (**unverified**).
- `Canale.IuS` here is the transmit rate in Hz (`10` → "[10 Hz]"), unlike `IuS` in the channel list.

## Parameters (`ParametersNoRec`)

Race Studio 3's "Parameters" tab, Lap Detection (**verified in RS3**): `LapTimeShowing` (ms, "Hold lap time for
8 sec"), `BeaconDetGps=1` → GPS Beacon, `BeaconDetGpsTh` (mm; 10000 shown as "Track Width 33 ft"),
`BeaconDetTrigTh` (ms, CAN optical beacon "Ignore additional lap signal for").

## Shift lights

`ShiftLightsUseMode=0` is "Use as gear shift lights" (vs. "Use for predictive time"); `ElencoShiftLights` holds
the rpm and color of each LED (**verified in RS3**).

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
