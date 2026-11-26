# Configuration

`inference.py --config <file>` (default `config/default.json`) reads every hardware parameter from one JSON file. The resolved NeuroSim parameters are written to `layer_record_<model>/neurosim_config.json` and passed to `NeuroSIM/main --config`.

```json
{
    "cell": "config/memory_cells/rram_neurosim_default.cell.yaml",
    "simulation": { "adc_precision": 5 },
    "neurosim": { "technode": 32 }
}
```

- Keys that are not set keep their default value. Keys starting with `_` are comments. Paths are relative to the repository root.
- Every value has one source. The NeuroSim parameters derived from `simulation` or from the cell file (see [Derived parameters](#derived-parameters)) may appear in `neurosim` only with the same value.
- Unknown keys and wrong types are errors. `inference.py` checks the config before the inference run.
- `python neurosim_config.py <config>` prints the resolved NeuroSim parameters. `./NeuroSIM/main --config <resolved.json> --dump-config <out.json> --check-config` lists all of them with their final values.

| File                                 | Contents                                                          |
|--------------------------------------|-------------------------------------------------------------------|
| `default.json`                       | Every `simulation` default and the main `neurosim` design options |
| `rram_cell_example.json`             | RRAM device from a cell file                                      |
| `capacitive_example.json`            | nvCap with uniformly spaced memory states                         |
| `capacitive_read_noise_example.json` | nvCap with conductance read noise                                 |
| `memory_cells/`                      | Memory cell files (RRAM and SRAM devices from the literature)     |

## Sections

| Key          | Description                                                                       |
|--------------|-----------------------------------------------------------------------------------|
| `cell`       | Path to a memory cell file, or `null`. See [Cell files](#cell-files)              |
| `simulation` | Python CIM simulation (accuracy)                                                  |
| `neurosim`   | NeuroSim C++ simulator (power, performance, area), overrides `NeuroSIM/Param.cpp` |

## `simulation`

| Key                 | Default            | Description                                                                                                   |
|---------------------|--------------------|---------------------------------------------------------------------------------------------------------------|
| `sub_array`         | `[128, 128]`       | Subarray size [rows, columns]. NeuroSim models square subarrays with `rows`                                   |
| `parallel_read`     | `128`              | Rows read in parallel (<= rows)                                                                               |
| `weight_precision`  | `8`                | Weight quantization bits                                                                                      |
| `input_precision`   | `8`                | Input (activation) quantization bits                                                                          |
| `dac_precision`     | `1`                | Input bits applied per cycle. Accuracy simulation only, NeuroSim is always bit-serial                         |
| `adc_precision`     | `7`                | ADC bits                                                                                                      |
| `bitcell`           | `1`                | Bits per memory cell (1 for SRAM)                                                                             |
| `mem_type`          | `"resistive"`      | `"resistive"` or `"capacitive"` (selects nvCap in NeuroSim)                                                   |
| `off_state`         | `0.006`            | Off state: conductance (S) or capacitance (F)                                                                 |
| `on_state`          | `0.102`            | On state: conductance (S) or capacitance (F)                                                                  |
| `mem_states_file`   | `"mem_states.csv"` | CSV with `states,mean,std` per memory state. `""` spaces the states evenly between `off_state` and `on_state` |
| `vdd`               | `1.0`              | Supply (input) voltage                                                                                        |
| `read_noise`        | `0.0`              | Std of the conductance read noise                                                                             |
| `output_noise`      | `0.0`              | Std of the output voltage noise. `-1` reads it from `output_noise_file`                                       |
| `output_noise_file` | `""`               | CSV with the output noise std                                                                                 |
| `t`                 | `1.0`              | Retention time                                                                                                |
| `v`                 | `0.0`              | Drift coefficient                                                                                             |
| `v_list`            | `[0.005, ...]` (8) | Drift coefficient per memory state                                                                            |
| `detect`            | `0`                | Drift direction: 0 random, 1 fixed                                                                            |
| `target`            | `0.0`              | Target of fixed-direction drift (0-1)                                                                         |
| `rate_stuck_0`      | `0.0`              | Fraction of cells stuck at 0                                                                                  |
| `rate_stuck_1`      | `0.0`              | Fraction of cells stuck at 1                                                                                  |

## Derived parameters

These NeuroSim parameters are set from other values, not in `neurosim`:

| NeuroSim parameter                 | Source                                       |
|------------------------------------|----------------------------------------------|
| `synapseBit`                       | `simulation.weight_precision`                |
| `numBitInput`                      | `simulation.input_precision`                 |
| `numRowSubArray`, `numColSubArray` | `simulation.sub_array`                       |
| `numRowParallel`                   | `simulation.parallel_read`                   |
| `cellBit`                          | `simulation.bitcell`                         |
| `levelOutput`                      | 2^`simulation.adc_precision`                 |
| `memcelltype` = 4                  | `simulation.mem_type` = `"capacitive"`       |
| device parameters                  | the cell file, see [Cell files](#cell-files) |

## `neurosim`

Defaults marked † depend on `technode`, `memcelltype`, `validated` or `levelOutput`, and follow them unless they are set explicitly. The values shown are for 22 nm RRAM. Boolean keys take `true`/`false` (or 0/1).

### Design options

| Key                                                  | Default      | Description                                                                                                                    |
|------------------------------------------------------|--------------|--------------------------------------------------------------------------------------------------------------------------------|
| `operationmode`                                      | `2`          | 1 conventional sequential, 2 conventional parallel, 3 BNN sequential, 4 BNN parallel, 5 XNOR sequential, 6 XNOR parallel       |
| `memcelltype`                                        | `2`          | 1 SRAM, 2 RRAM, 3 FeFET, 4 nvCap                                                                                               |
| `accesstype`                                         | `1`          | 1 CMOS (1T1R), 2 BJT, 3 diode, 4 none (crossbar)                                                                               |
| `transistortype`                                     | `1`          | 1 conventional                                                                                                                 |
| `deviceroadmap`                                      | `2`          | 1 HP, 2 LSTP                                                                                                                   |
| `technode`                                           | `22`         | Technology node (nm): 130, 90, 65, 45, 32, 22, 14, 10, 7, 5, 3, 2, 1. RRAM needs >= 22, nvCap 22, HP > 14                      |
| `temp`                                               | `300`        | Temperature (K). Must be 300 at 14 nm and below                                                                                |
| `clkFreq`                                            | `1e9`        | Clock frequency (Hz). Lowered to the sensing delay if `synchronous`                                                            |
| `synchronous`                                        | `true`       | Synchronous design, clock set by the sensing delay                                                                             |
| `pipeline`                                           | `true`       | Pipelined processing (false: layer by layer)                                                                                   |
| `speedUpDegree`                                      | `8`          | Pipeline speed-up, capped at the idle-free upper bound                                                                         |
| `novelMapping`                                       | `true`       | Novel weight mapping (false: conventional, needed for swin_t)                                                                  |
| `SARADC`                                             | `false`      | SAR ADC (false: multilevel sense amplifier)                                                                                    |
| `currentMode`                                        | `false`      | Current sense amplifier in the MLSA (false: voltage, required for nvCap)                                                       |
| `chipActivation`                                     | `true`       | Activation units outside the tiles (false: inside)                                                                             |
| `reLu`                                               | `true`       | ReLU activation (false: sigmoid)                                                                                               |
| `Activationtype`                                     | `true`       | Activation implemented in SRAM (false: RRAM)                                                                                   |
| `validated`                                          | `true`       | Apply the silicon calibration factors `alpha`-`zeta`                                                                           |
| `globalBusType`                                      | `false`      | Global bus: false X-Y bus, true H-tree                                                                                         |
| `globalBufferType`                                   | `false`      | Global buffer: false register file, true SRAM                                                                                  |
| `globalBufferCoreSizeRow`, `globalBufferCoreSizeCol` | `128`, `128` | Global buffer core size                                                                                                        |
| `tileBufferType`                                     | `false`      | Tile buffer: false register file, true SRAM                                                                                    |
| `tileBufferCoreSizeRow`, `tileBufferCoreSizeCol`     | `32`, `32`   | Tile buffer core size                                                                                                          |
| `peBufferType`                                       | `false`      | PE buffer: false register file, true SRAM                                                                                      |
| `sync_data_transfer`                                 | `0`          | Synchronous data transfer. Needs H-tree, chipActivation, novelMapping, pipeline, synchronous and a register-file global buffer |
| `algoWeightMax`, `algoWeightMin`                     | `1`, `-1`    | Algorithm weight range                                                                                                         |

### Subarray and periphery

| Key                                                 | Default       | Description                                                                                                       |
|-----------------------------------------------------|---------------|-------------------------------------------------------------------------------------------------------------------|
| `numColMuxed`                                       | `8`           | Columns sharing one ADC (eNVM, FeFET) or sense amplifier (SRAM)                                                   |
| `dumcolshared`                                      | `128` †       | Sense amplifiers sharing one dummy column (default `levelOutput`)                                                 |
| `relaxArrayCellHeight`, `relaxArrayCellWidth`       | `0`, `0`      | Relax the cell height/width in the array layout                                                                   |
| `inputtoggle`                                       | `0.18`        | Input bit toggle rate for interconnect energy (VGG8-CIFAR10 0.18, ResNet34-ImageNet 0.29, ResNet18-ImageNet 0.33) |
| `outputtoggle`                                      | `0.5`         | Output bit toggle rate                                                                                            |
| `globalBusDelayTolerance`                           | `0.1`         | Global H-tree latency relaxed to (1+x) x optimum, trading for energy                                              |
| `localBusDelayTolerance`                            | `0.1`         | Same for the tile-level bus                                                                                       |
| `treeFoldedRatio`                                   | `4`           | H-tree folding ratio in the layout                                                                                |
| `maxGlobalBusWidth`                                 | `2048`        | Upper bound of the global bus width. Raise it for high `speedUpDegree`                                            |
| `sizingfactor_MUX`                                  | `110` †       | Final driver size of the row decoder MUX                                                                          |
| `sizingfactor_WLdecoder`                            | `1`           | Final driver size of the WL decoder                                                                               |
| `newswitchmatrixsizeratio`, `switchmatrixsizeratio` | `14`, `0.2` † | Switch matrix sizing                                                                                              |
| `buffernumber`, `buffersizeratio`                   | `0`, `0` †    | Buffers inserted on the row wires and their size                                                                  |
| `speciallayout`                                     | `1`           | Special layout for GAA nodes (1, 2 nm)                                                                            |

### Memory cell

The cell file is the usual way to set these.

| Key                                                         | Default           | Description                                                                                                                  |
|-------------------------------------------------------------|-------------------|------------------------------------------------------------------------------------------------------------------------------|
| `resistanceOn`, `resistanceOff`                             | `6e3`, `1.02e5` † | On/off resistance at the read voltage (ohm). nvCap: 1e20 and 1e20 x on/off ratio                                             |
| `resistanceAccess`                                          | `1500` †          | 1T1R access transistor resistance, 0.25 x `resistanceOn` (from `widthAccessCMOS` if that is set)                             |
| `widthAccessCMOS`                                           | `1` †             | Access transistor width (F, fins at 14 nm and below). SRAM, and 1T1R if set explicitly (otherwise sized from `resistanceOn`) |
| `heightInFeatureSize1T1R`, `widthInFeatureSize1T1R`         | `4`, `12` †       | 1T1R (and nvCap) cell size (F)                                                                                               |
| `heightInFeatureSizeCrossbar`, `widthInFeatureSizeCrossbar` | `2`, `2`          | Crossbar cell size (F)                                                                                                       |
| `heightInFeatureSizeSRAM`, `widthInFeatureSizeSRAM`         | `10`, `28` †      | SRAM cell size (F)                                                                                                           |
| `widthSRAMCellNMOS`, `widthSRAMCellPMOS`                    | `1`, `1` †        | SRAM transistor widths (F)                                                                                                   |
| `minSenseVoltage`                                           | `0.1`             | SRAM sense amplifier minimum voltage (V)                                                                                     |
| `readVoltage`                                               | `0.55` †          | Cell read voltage (V). Fixed per node for the ADC model, override with care                                                  |
| `readPulseWidth`                                            | `1e-8`            | Read pulse width (s)                                                                                                         |
| `accessVoltage`                                             | `1.1` †           | 1T1R access gate voltage (V)                                                                                                 |
| `writeVoltage`                                              | `2`               | Write voltage (V). Level shifters are added above 1.5 V                                                                      |
| `chargeDelay`                                               | `5e-9`            | nvCap charge transfer time (s)                                                                                               |

### Calibration (used when `validated`)

| Key       | Default  | Description                                     |
|-----------|----------|-------------------------------------------------|
| `alpha`   | `1.44` † | Level shifter wiring area                       |
| `beta`    | `1.4` †  | Sensing cycle latency                           |
| `gamma`   | `0.5` †  | DFF switching activity (shift-add, accumulator) |
| `delta`   | `0.15` † | Adder switching activity                        |
| `epsilon` | `0.05` † | Control circuit switching activity              |
| `zeta`    | `1.22` † | Post-layout energy increase                     |

## Cell files

Cell files use the NVSim/NVMExplorer format: `-Key: value` lines with `#` comments. A cell file sets the NeuroSim parameters below and `simulation.mem_type`, `on_state` and `off_state`, so a config with a cell file does not set those. Keys a cell file leaves out keep their defaults.

| Cell key                                                              | Sets                                                                                              |
|-----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| `-MemCellType`                                                        | `memcelltype`: SRAM, RRAM/memristor, FeFET, nvCap (PCRAM, STT-MRAM modeled as RRAM). Required     |
| `-DeviceRoadmap -1LP 1HP 2LSTP`                                       | `deviceroadmap` (1 or 2, LP is not available)                                                     |
| `-CellArea (F^2)`, `-CellAspectRatio`                                 | Cell height = sqrt(area x ratio), width = sqrt(area / ratio), for the SRAM, 1T1R or crossbar cell |
| `-CellHeight (F)`, `-CellWidth (F)`                                   | Cell height and width directly, instead of the area                                               |
| `-AccessType`                                                         | `accesstype`: CMOS, BJT, diode, None (not used for SRAM)                                          |
| `-AccessCMOSWidth (F)`                                                | `widthAccessCMOS` (SRAM and 1T1R; NeuroSim derives the access resistance from it)                 |
| `-SRAMCellNMOSWidth (F)`, `-SRAMCellPMOSWidth (F)`                    | `widthSRAMCellNMOS`, `widthSRAMCellPMOS` (SRAM)                                                   |
| `-MinSenseVoltage (mV)`                                               | `minSenseVoltage` (SRAM)                                                                          |
| `-ResistanceOn (ohm)`, `-ResistanceOff (ohm)` (or `...AtReadVoltage`) | `resistanceOn`, `resistanceOff`, `on_state` = 1/Ron, `off_state` = 1/Roff (RRAM, FeFET)           |
| `-CapacitanceOn (F)`, `-CapacitanceOff (F)`                           | nvCap on/off ratio, `on_state`, `off_state`                                                       |
| `-ChargeDelay (ns)`                                                   | `chargeDelay` (nvCap)                                                                             |
| `-ReadMode`                                                           | `currentMode`: current or voltage                                                                 |
| `-ReadPulse (ns)`                                                     | `readPulseWidth`                                                                                  |
| `-AccessVoltage (V)`                                                  | `accessVoltage`                                                                                   |
| `-SetVoltage (V)`                                                     | `writeVoltage`                                                                                    |

Ignored, and listed in the log: `-ReadVoltage` (NeuroSim fixes it per node, use `neurosim.readVoltage`), `-AccessTransistorResistance` (computed from `-AccessCMOSWidth` or Ron), write pulses and energies, and the hwcomponents energy and capacitance multipliers.
