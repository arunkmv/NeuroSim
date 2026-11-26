# DNN+NeuroSim V1.5

The DNN+NeuroSim framework was developed by [Prof. Shimeng Yu's group](https://shimeng.ece.gatech.edu/) (Georgia Institute of Technology). The model is made publicly available on a non-commercial basis. Copyright of the model is maintained by the developers, and the model is distributed under the terms of the [Creative Commons Attribution-NonCommercial 4.0 International Public License](http://creativecommons.org/licenses/by-nc/4.0/legalcode)

## What's New in Version 1.5 (May 1, 2025)

This version introduces significant improvements to the inference engine for compute-in-memory accelerators:

### 1. Enhanced Neural Network Support
- **Custom Model Integration**: Design and use your own neural network architectures from PyTorch, PyTorch Hub, or HuggingFace
- **Model Quantization**: Seamless integration with NVIDIA TensorRT for post-training quantization
- **Pre-trained Models**: Includes pre-trained models (VGG8 for CIFAR-10, ResNet18 for CIFAR-100). Models trained on ImageNet dataset (ResNet-50 and Swin-T) are downloaded from PyTorch hub. Currently supported models are ResNet18 to ResNet151 and Swin-T. Users can easily add support for more models by following the code in quantize.py
- **Transformer Support**: Added capability to simulate transformer architectures like Swin-T

### 2. Flexible Noise Modeling
- **Comprehensive Device Non-idealities**: Model device variation, stuck-at-faults, retention, and more
- **Statistical Noise Models**: Import noise profiles from SPICE simulations or real silicon measurements
- **Custom Memory States**: Define detailed memory cell characteristics through CSV configuration

### 3. New Memory Technology Support
- **Non-volatile Capacitive Memory (nvCap-CIM)**: Full support for charge-based computation
- Configure nvCap in the hardware config (see `config/capacitive_example.json`): `"mem_type": "capacitive"` in `simulation` selects `memcelltype` 4, and the `neurosim` section sets the other nvCap parameters:
  ```json
  "neurosim": { "accesstype": 4, "chargeDelay": 5e-9 }
  ```

### 4. Performance Improvements
- Up to 6.5x faster runtime compared to V1.5
- Optimized PyTorch integration for accelerated computation

## Installation Instructions
1. Download the tool from Github
```bash
git clone https://github.com/neurosim/NeuroSim
cd NeuroSim
git checkout 2DInferenceV1.5
```
2. Set the environment name (first line) and install folder prefix (last line) in environment.yml

3. Create conda environment and activate the environment 
```bash
conda env create -f environment.yml
conda activate neurosim
```

4. Install TensorRT
```bash
cd pytorch-quantization
pip install -e .
```

5. Compile hardware evaluation code
```bash
cd ../NeuroSIM
make
```

## Dataset Preparation
For ImageNet dataset, use the provided script to prepare the data:
```bash
mkdir -p datasets/imagenet
cd datasets/imagenet
# Copy the get_imagenet.sh script to this directory
bash get_imagenet.sh
```
This script will download and organize the ImageNet dataset in the correct format. When running inference, provide this path with the `--data_path` parameter.

## Key Files and Components

### Core Components
- **inference.py**: Main entry point that runs the inference simulation with hardware modeling
  - Controls simulation parameters (hardware configuration, noise models, quantization settings)
  - Provides command-line interface for all simulation options
  - Manages evaluation and hardware performance analysis workflow

- **quantize.py**: Handles neural network model loading and quantization
  - Loads models from local files, PyTorch Hub, or HuggingFace
  - Integrates with TensorRT for post-training quantization
  - Maps neural network operations to compute-in-memory equivalents
  - Example framework for supporting custom model architectures

- **NeuroSIM/**: C++ hardware simulation backend
  - Detailed circuit-level modeling for power, performance, area estimation
  - Component library for various memory technologies and peripheral circuits
  - Technology scaling parameters for different nodes

- **pytorch-quantization/pytorch_quantization/cim**: NeuroSim integration with TensorRT 
  - Custom CIM (Compute-In-Memory) module implementation
  - Hardware-aware quantization for memory array operation

## Running Examples

All hardware parameters are set in a JSON config file passed with `--config` (default: `config/default.json`). The command line only selects the workload and the run.

```bash
# Example 1: VGG8 on CIFAR-10 with resistive memory (config/default.json)
python inference.py --dataset cifar10 --model vgg8 --hardware 1

# Example 2: ResNet18 on CIFAR-100 with capacitive memory
python inference.py --dataset cifar100 --model resnet18 --hardware 1 --config config/capacitive_example.json

# Example 3: ResNet50 on ImageNet with capacitive memory and read noise
python inference.py --dataset imagenet --model resnet50 --hardware 1 --config config/capacitive_read_noise_example.json

# Example 4: RRAM device described by a memory cell file
python inference.py --dataset cifar10 --model vgg8 --hardware 1 --config config/rram_cell_example.json
```

## Hardware Configuration

A config file has up to three sections. Keys that are not set take their default values, so a config only needs the values you change. `config/default.json` lists every default.

```json
{
    "cell": "config/memory_cells/rram_neurosim_default.cell.yaml",
    "simulation": { "adc_precision": 5, "bitcell": 2 },
    "neurosim": { "technode": 22, "pipeline": true }
}
```

| Section | Contents |
|---------|----------|
| `cell` | Optional path to a memory cell file (device parameters), see [Memory Cell Files](#memory-cell-files) |
| `simulation` | Hardware parameters of the Python accuracy simulation, see the tables below |
| `neurosim` | Parameters of the C++ PPA simulator (`NeuroSIM/Param.cpp`), see [NeuroSim Parameters](#neurosim-parameters) |

Every value has a single source, so the accuracy and the PPA simulations always model the same hardware. The NeuroSim parameters below are derived from `simulation` (or from the cell file). Setting them in `neurosim` as well is an error unless the value is the same.

| NeuroSim parameter | Derived from |
|--------------------|--------------|
| `synapseBit`, `numBitInput` | `weight_precision`, `input_precision` |
| `numRowSubArray`, `numColSubArray` | `sub_array` |
| `numRowParallel` | `parallel_read` |
| `cellBit` | `bitcell` |
| `levelOutput` | 2^`adc_precision` |
| `memcelltype` = 4 (nvCap) | `mem_type` = `"capacitive"` |

Keys starting with `_` are comments. Paths in the config are relative to the repository root. `inference.py` writes the resolved NeuroSim parameters to `layer_record_<model>/neurosim_config.json` and checks them with NeuroSim before the inference run starts.

### Memory Configuration Parameters (`simulation`)
| Parameter | Description | Example Values |
|-----------|-------------|----------------|
| `mem_type` | Memory cell type (resistive/capacitive) | "resistive", "capacitive" |
| `bitcell` | Cell precision (bits per cell) | 1, 2, 4 |
| `sub_array` | Size of subArray [rows, columns] | [128, 128], [64, 64] |
| `parallel_read` | Number of rows read in parallel | 128, 64, 32 |

### Memory State Parameters (`simulation`)
| Parameter | Description | Usage |
|-----------|-------------|-------|
| `mem_states_file` | Path to CSV with memory state characteristics | "mem_states.csv" |
| `off_state` | Device off state (conductance (S) or capacitance (F)) | 1e-15 |
| `on_state` | Device on conductance/capacitance | 25e-15 |
| `vdd` | Supply voltage | 1.0 |

**Note**: For `mem_states_file`, you can:
- Provide a path to a CSV file with detailed memory state definitions
- Set to empty string (`""`) to use the `off_state` and `on_state` parameters instead

### Noise Modeling Parameters (`simulation`)
| Parameter | Description | Usage |
|-----------|-------------|-------|
| `read_noise` | Standard deviation of conductance read noise | 0.0, 0.1 |
| `output_noise` | Standard deviation of output voltage noise | 0.0, 0.1 |
| `output_noise_file` | Path to CSV with output noise statistics | "output_noise.csv" |

**Note**: For `output_noise`:  
- Set to a positive value for uniform noise distribution
- Set to `-1` to load the output statistics from the file specified by `output_noise_file`

### Reliability Parameters (`simulation`)
| Parameter | Description | Usage |
|-----------|-------------|-------|
| `t` | Retention time | 1, 1000, 1e6 |
| `v` | Drift coefficient | 0.00, 0.01 |
| `v_list` | Drift coefficient per memory state | [0.005, 0.005, ...] |
| `detect` | Drift direction (0: random, 1: fixed) | 0, 1 |
| `target` | Drift target for fixed direction | 0.0, 0.5, 1.0 |
| `rate_stuck_0` | Rate of cells stuck at 0 | 0.00, 0.01 |
| `rate_stuck_1` | Rate of cells stuck at 1 | 0.00, 0.01 |

### Quantization Parameters
| Parameter | Description | Usage |
|-----------|-------------|-------|
| `weight_precision` (`simulation`) | Bits for weight quantization | 8, 6, 4 |
| `input_precision` (`simulation`) | Bits for input quantization | 8, 6, 4 |
| `dac_precision` (`simulation`) | DAC precision | 1, 4, 8 |
| `adc_precision` (`simulation`) | ADC precision | 7, 5, 3 |
| `--input_calib_method` (command line) | Input calibration method | "max", "histogram" |
| `--weight_calib_method` (command line) | Weight calibration method | "max", "histogram" |

**Note: dac_precision is only supported in the software backbone (inference accuracy simulations). All PPA simulations will use bit-serial mode regardless of what dac_precision is set to.**

Every parameter is described in [`config/README.md`](config/README.md).

### NeuroSim Parameters

The `neurosim` section overrides the defaults in `NeuroSIM/Param.cpp` without recompiling. The design options (`operationmode`, `memcelltype`, `accesstype`, `deviceroadmap`, bus and buffer types, `SARADC`, `currentMode`, `pipeline`, `speedUpDegree`, `synchronous`, `clkFreq`, `temp`, `technode`, `inputtoggle`, ...) are documented in `Param.cpp`. To list every parameter with its resolved value:

```bash
./NeuroSIM/main --config config.json --dump-config all.json --check-config
```

Some defaults depend on `technode` or `memcelltype` (driver sizing, switch matrix ratios, SRAM cell size, `readVoltage`, the nvCap cell values) and on `levelOutput` (`dumcolshared`). They are recomputed when those change, unless you set them explicitly. For this reason `config/default.json` does not list them. Unknown parameters and wrong types are rejected.

NeuroSim can also be run directly with a flat JSON object of these parameters:

```bash
./NeuroSIM/main --config params.json ./NeuroSIM/NetWork_vgg8.csv 8 8 128 128 <weight/input file pairs>
python neurosim_config.py config/my_config.json > params.json   # resolve an inference.py config
```

### Memory Cell Files

A cell file describes the memory device in the NVSim/NVMExplorer format (`-Key: value` lines, `#` comments), as used by CiMLoop and hwcomponents-neurosim. Examples are in `config/memory_cells/`. Keys that a cell file does not set keep their defaults. The cell file maps to these parameters:

| Cell file key | Parameter |
|---------------|-----------|
| `-MemCellType` | `memcelltype`: SRAM, RRAM (memristor; PCRAM and STT-MRAM are modeled as RRAM), FeFET, nvCap |
| `-CellArea (F^2)`, `-CellAspectRatio` (height/width) | cell height and width (SRAM, 1T1R, or crossbar), or set `-CellHeight (F)` and `-CellWidth (F)` |
| `-AccessType` | `accesstype`: CMOS, BJT, diode, None (not used for SRAM) |
| `-DeviceRoadmap -1LP 1HP 2LSTP` | `deviceroadmap` (LP is not available in NeuroSim 1.5) |
| `-ResistanceOn (ohm)`, `-ResistanceOff (ohm)` (or `...AtReadVoltage`) | `resistanceOn`, `resistanceOff`, and `simulation.on_state` = 1/Ron, `off_state` = 1/Roff |
| `-CapacitanceOn (F)`, `-CapacitanceOff (F)`, `-ChargeDelay (ns)` (nvCap) | on/off ratio, `chargeDelay`, and `simulation.on_state`/`off_state` |
| `-AccessCMOSWidth (F)` | `widthAccessCMOS`: access transistor width of SRAM and 1T1R cells (NeuroSim derives the 1T1R access resistance from it) |
| `-SRAMCellNMOSWidth (F)`, `-SRAMCellPMOSWidth (F)`, `-MinSenseVoltage (mV)` | SRAM transistor sizes and sense voltage |
| `-ReadMode` | `currentMode` (current or voltage sense amplifier) |
| `-ReadPulse (ns)`, `-AccessVoltage (V)`, `-SetVoltage (V)` | `readPulseWidth`, `accessVoltage`, `writeVoltage` |

The cell file also sets `simulation.mem_type`, so a config with a cell file must not set `mem_type`, `on_state`, or `off_state` to other values. The remaining keys are ignored, and `inference.py` logs which ones:
- `-ReadVoltage (V)`: NeuroSim fixes the read voltage per technology node for its ADC model. Set `neurosim.readVoltage` to override it.
- `-AccessTransistorResistance (ohm)`: NeuroSim computes it from `-AccessCMOSWidth (F)`. Without a width, it sizes the 1T1R access transistor for 0.25 x the on resistance, and stops with an error if that transistor is wider than the cell.
- Write energies and pulses, and the hwcomponents calibration multipliers.

## Adding Custom Models

To add your own neural network model:

1. Create a model definition file (follow examples in `models/vgg.py` or `models/resnet.py`)
2. Train your model using PyTorch and save the weights
3. Add your model to `quantize.py` by following the templates for existing models
4. For models from PyTorch Hub or HuggingFace, use the loading examples in `quantize.py`
5. Specify `model` parameter when running `inference.py`

## Citation

If you use the tool or adapt the tool in your work or publication, you are required to cite the following reference:

**_J. Read, M-Y. Lee, W-H. Huang, Y-C. Luo, A. Lu, S. Yu, ※[NeuroSim V1.5: Improved Software Backbone for Benchmarking Compute-in-Memory Accelerators with Device and Circuit-level Non-idealities](https://arxiv.org/abs/2505.02314), *§ arXiv, 2025._**

**_J. Lee, A. Lu, W. Li, S. Yu, ※[NeuroSim V1.4: Extending Technology Support for Digital Compute-in-Memory Toward 1nm Node](https://ieeexplore.ieee.org/document/10443264), *§ IEEE Transactions on Circuits and Systems I: Regular Papers*, 2024._**

**_X. Peng, S. Huang, Y. Luo, X. Sun and S. Yu, ※[DNN+NeuroSim: An End-to-End Benchmarking Framework for Compute-in-Memory Accelerators with Versatile Device Technologies](https://ieeexplore-ieee-org.prx.library.gatech.edu/document/8993491), *§ IEEE International Electron Devices Meeting (IEDM)*, 2019._**

## Update
:star2: [2025.06.27] Image normalization of ImageNet dataset is updated for Swin Transformer following PyTorch Libraries. Software top-1 accuracy: 81.7% (previous: 80.1%)

## Contributors and Support

Developers: [James Read](mailto:jread6@gatech.edu) :two_men_holding_hands: [Ming-Yen Lee](mailto:mlee838@gatech.edu) :two_men_holding_hands: [Junmo Lee](mailto:junmolee@gatech.edu) :couple: [Anni Lu](mailto:alu75@gatech.edu) :two_women_holding_hands: [Xiaochen Peng](mailto:xpeng76@gatech.edu) :two_women_holding_hands: [Shanshi Huang](mailto:shuang406@gatech.edu).

This research is supported by NSF CAREER award, NSF/SRC E2CDA program, the ASCENT center (SRC/DARPA JUMP 1.0) and the PRISM and CHIMES centers (SRC/DARPA JUMP 2.0).

If you have logistic questions or comments on the model, please contact :man: [Prof. Shimeng Yu](mailto:shimeng.yu@ece.gatech.edu), and if you have technical questions or comments, please contact :man: [James Read](mailto:jread6@gatech.edu) or :man: [Ming-Yen Lee](mailto:mlee838@gatech.edu) :man: [Junmo Lee](mailto:junmolee@gatech.edu).

## References related to this tool
1. J. Read, M-Y. Lee, W-H. Huang, Y-C. Luo, A. Lu, S. Yu, "NeuroSim V1.5: Improved Software Backbone for Benchmarking Compute-in-Memory Accelerators with Device and Circuit-level Non-idealities," arXiv, 2025.
2. Y. -C. Luo, J. Read, A. Lu and S. Yu, "A Cross-layer Framework for Design Space and Variation Analysis of Non-Volatile Ferroelectric Capacitor-Based Compute-in-Memory Accelerators," 2024 29th Asia and South Pacific Design Automation Conference (ASP-DAC), 2024.
3. J. Lee, A. Lu, W. Li, S. Yu, ※NeuroSim V1. 4: Extending Technology Support for Digital Compute-in-Memory Toward 1nm Node, *§ IEEE Transactions on Circuits and Systems I: Regular Papers, 2024.
4. A. Lu, X. Peng, W. Li, H. Jiang, S. Yu, ※NeuroSim simulator for compute-in-memory hardware accelerator: validation and benchmark, *§ Frontiers in Artificial Intelligence, vol. 4, 659060, 2021.
5. X. Peng, S. Huang, Y. Luo, X. Sun and S. Yu, ※DNN+NeuroSim: An End-to-End Benchmarking Framework for Compute-in-Memory Accelerators with Versatile Device Technologies, *§ IEEE International Electron Devices Meeting (IEDM)*, 2019.
6. X. Peng, R. Liu, S. Yu, ※Optimizing weight mapping and data flow for convolutional neural networks on RRAM based processing-in-memory architecture, *§ IEEE International Symposium on Circuits and Systems (ISCAS)*, 2019.
7. P.-Y. Chen, S. Yu, ※Technological benchmark of analog synaptic devices for neuro-inspired architectures, *§ IEEE Design & Test*, 2019.
8. P.-Y. Chen, X. Peng, S. Yu, ※NeuroSim: A circuit-level macro model for benchmarking neuro-inspired architectures in online learning, *§ IEEE Trans. CAD*, 2018.
9. X. Sun, S. Yin, X. Peng, R. Liu, J.-S. Seo, S. Yu, ※XNOR-RRAM: A scalable and parallel resistive synaptic architecture for binary neural networks,*§ ACM/IEEE Design, Automation & Test in Europe Conference (DATE)*, 2018.
10. P.-Y. Chen, X. Peng, S. Yu, ※NeuroSim+: An integrated device-to-algorithm framework for benchmarking synaptic devices and array architectures, *§ IEEE International Electron Devices Meeting (IEDM)*, 2017.
11. P.-Y. Chen, S. Yu, ※Partition SRAM and RRAM based synaptic arrays for neuro-inspired computing,*§ IEEE International Symposium on Circuits and Systems (ISCAS)*, 2016.
12. P.-Y. Chen, D. Kadetotad, Z. Xu, A. Mohanty, B. Lin, J. Ye, S. Vrudhula, J.-S. Seo, Y. Cao, S. Yu, ※Technology-design co-optimization of resistive cross-point array for accelerating learning algorithms on chip,*§ IEEE Design, Automation & Test in Europe (DATE)*, 2015.
13. S. Wu, et al., ※Training and inference with integers in deep neural networks,*§ arXiv: 1802.04680*, 2018.
14. github.com/boluoweifenda/WAGE
15. github.com/stevenygd/WAGE.pytorch
16. github.com/aaron-xichen/pytorch-playground
