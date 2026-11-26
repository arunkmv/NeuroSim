"""Hardware configuration shared by the Python CIM simulation and the NeuroSim C++ simulator.

A config file (--config, see config/default.json) is a JSON object with up to three sections:

    "cell":       optional path to a memory cell file (NVSim-style "-Key: value" lines, see config/memory_cells/)
    "simulation": hardware parameters of the Python CIM simulation (SIMULATION_DEFAULTS)
    "neurosim":   NeuroSim parameters (NeuroSIM/Param.cpp, list them with ./NeuroSIM/main --dump-config <file> --check-config)

Every value has a single source. The NeuroSim parameters that the simulation also uses (precisions, subarray size,
ADC levels...) are derived from the "simulation" section, and the device parameters from the cell file. Setting
one of them again in "neurosim" is only allowed if the value is the same.
"""
import json
import math
import re
import subprocess

SIMULATION_DEFAULTS = {
    'sub_array': [128, 128],        # size of subArray [rows, columns]
    'parallel_read': 128,           # number of rows read in parallel (<= subArray rows)
    'weight_precision': 8,          # number of bits to quantize the weights to
    'input_precision': 8,           # number of bits to quantize the inputs to
    'dac_precision': 1,             # DAC precision (bits per input cycle)
    'adc_precision': 7,             # ADC precision
    'bitcell': 1,                   # cell precision (bits per cell)
    'mem_type': 'resistive',        # resistive | capacitive
    'off_state': 6e-3,              # device off state (conductance (S) or capacitance (F))
    'on_state': 0.102,               # device on state
    'mem_states_file': 'mem_states.csv',  # .csv with mean and std of each memory state, "" to use off_state/on_state
    'vdd': 1.0,                     # supply voltage
    'read_noise': 0.0,              # std of conductance read noise
    'output_noise': 0.0,            # std of output voltage noise, -1 to load it from output_noise_file
    'output_noise_file': '',        # .csv with the output std
    't': 1.0,                       # retention time
    'v': 0.0,                       # drift coefficient
    'v_list': [0.005] * 8,          # drift coefficient per memory state
    'detect': 0,                    # 1: fixed-direction drift, 0: random drift
    'target': 0.0,                  # drift target for fixed-direction drift, range 0-1
    'rate_stuck_0': 0.0,            # rate of cells stuck at 0, range 0-1
    'rate_stuck_1': 0.0,            # rate of cells stuck at 1, range 0-1
}

SECTIONS = ('cell', 'simulation', 'neurosim')


class ConfigError(Exception):
    pass


def _check_type(key, value, default):
    if isinstance(default, bool) or isinstance(value, bool):
        ok = isinstance(value, bool) and isinstance(default, bool)
    elif isinstance(default, float):
        ok = isinstance(value, (int, float))
    else:
        ok = isinstance(value, type(default))
    if not ok:
        raise ConfigError(f'simulation.{key} must be of type {type(default).__name__}, got {value!r}')


def _merge(section, name, key, value, source):
    """Set a derived value, unless the user already set a different one."""
    if key in section and section[key] != value:
        raise ConfigError(f'{name}.{key} = {section[key]!r} conflicts with {value!r} derived from {source}. '
                          f'Remove {key} from "{name}" and set it through {source}.')
    section[key] = value


# ---------------------------------------------------------------------------------------------------------------------
# Memory cell files

_CELL_LINE = re.compile(r'^(-[^:#]+?)\s*:\s*([^#]*?)\s*(#.*)?$')

_CELL_TYPES = {'sram': 1, 'rram': 2, 'memristor': 2, 'fefet': 3, 'nvcap': 4}
_CELL_TYPES_AS_RRAM = {'pcram', 'pcm', 'mram', 'sttram', 'stt-mram'}   # no dedicated NeuroSim model
_ACCESS_TYPES = {'cmos': 1, 'bjt': 2, 'diode': 3, 'none': 4}


def read_cell(path):
    """Parse a cell file: "-Key: value" lines, '#' and '//' comments. Later lines override earlier ones."""
    cell = {}
    try:
        with open(path) as f:
            lines = f.readlines()
    except OSError as e:
        raise ConfigError(f'cannot read cell file {path}: {e}')
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith('#') or line.startswith('//'):
            continue
        m = _CELL_LINE.match(line)
        if m is None:
            raise ConfigError(f'{path}:{n}: expected "-Key: value", got {line!r}')
        value = m.group(2)
        try:
            value = float(value)
        except ValueError:
            pass
        cell[m.group(1)] = value
    return cell


def translate_cell(cell, path, neurosim):
    """Map a parsed cell file to NeuroSim parameters and simulation parameters.

    neurosim is the user's "neurosim" section, used for parameters the cell file does not set (access type).
    Returns (neurosim parameters, simulation parameters, notes).
    """
    out, sim, notes, used = {}, {}, [], set()

    def get(*keys):
        for key in keys:
            if key in cell:
                used.add(key)
                return cell[key]
        return None

    def number(*keys):
        value = get(*keys)
        if value is not None and not isinstance(value, float):
            raise ConfigError(f'{path}: {keys[0]} must be a number, got {value!r}')
        return value

    def ignore(key, reason):
        if key in cell:
            used.add(key)
            notes.append(f'{key} ignored: {reason}')

    kind = get('-MemCellType')
    if kind is None:
        raise ConfigError(f'{path}: -MemCellType is required')
    kind = str(kind).lower()
    if kind in _CELL_TYPES_AS_RRAM:
        notes.append(f'-MemCellType {kind} is modeled as RRAM (NeuroSim has no dedicated model)')
        memcelltype = 2
    elif kind in _CELL_TYPES:
        memcelltype = _CELL_TYPES[kind]
    else:
        raise ConfigError(f'{path}: unknown -MemCellType {kind!r}, expected one of '
                          f'{sorted(_CELL_TYPES) + sorted(_CELL_TYPES_AS_RRAM)}')
    out['memcelltype'] = memcelltype
    sram, nvcap = memcelltype == 1, memcelltype == 4

    roadmap = number('-DeviceRoadmap -1LP 1HP 2LSTP')
    if roadmap is not None:
        if roadmap not in (1, 2):
            raise ConfigError(f'{path}: -DeviceRoadmap {roadmap:g} is not supported by NeuroSim 1.5 '
                              f'(1: HP, 2: LSTP; LP is not available)')
        out['deviceroadmap'] = int(roadmap)

    # access device and cell size
    if sram:
        ignore('-AccessType', 'SRAM access transistors are set by -AccessCMOSWidth')
    else:
        access = get('-AccessType')
        if access is not None:
            if str(access).lower() not in _ACCESS_TYPES:
                raise ConfigError(f'{path}: unknown -AccessType {access!r}, expected one of {sorted(_ACCESS_TYPES)}')
            out['accesstype'] = _ACCESS_TYPES[str(access).lower()]
    height, width = number('-CellHeight (F)'), number('-CellWidth (F)')
    area, ratio = number('-CellArea (F^2)'), number('-CellAspectRatio')
    if height is None and width is None and area is not None:
        ratio = 1.0 if ratio is None else ratio     # height / width, as in NVSim
        height, width = math.sqrt(area * ratio), math.sqrt(area / ratio)
    elif (height is None) != (width is None):
        raise ConfigError(f'{path}: set both -CellHeight (F) and -CellWidth (F), or -CellArea (F^2)')
    if height is not None:
        if sram:
            family = 'SRAM'
        elif nvcap or out.get('accesstype', neurosim.get('accesstype', 1)) == 1:
            family = '1T1R'
        else:
            family = 'Crossbar'
        out['heightInFeatureSize' + family] = height
        out['widthInFeatureSize' + family] = width

    # SRAM transistors
    if sram:
        for key, param in (('-AccessCMOSWidth (F)', 'widthAccessCMOS'), ('-SRAMCellNMOSWidth (F)', 'widthSRAMCellNMOS'),
                           ('-SRAMCellPMOSWidth (F)', 'widthSRAMCellPMOS')):
            value = number(key)
            if value is not None:
                out[param] = value
        sense = number('-MinSenseVoltage (mV)')
        if sense is not None:
            out['minSenseVoltage'] = sense * 1e-3
    else:
        if out.get('accesstype', neurosim.get('accesstype', 1)) == 1:
            # 1T1R: NeuroSim derives the access resistance from this width (otherwise it sizes it for 0.25 x Ron)
            value = number('-AccessCMOSWidth (F)')
            if value is not None:
                out['widthAccessCMOS'] = value
        else:
            ignore('-AccessCMOSWidth (F)', 'no access transistor')
        for key in ('-SRAMCellNMOSWidth (F)', '-SRAMCellPMOSWidth (F)', '-MinSenseVoltage (mV)'):
            ignore(key, 'SRAM only')

    # memory states
    r_on = number('-ResistanceOnAtReadVoltage (ohm)', '-ResistanceOn (ohm)')
    r_off = number('-ResistanceOffAtReadVoltage (ohm)', '-ResistanceOff (ohm)')
    c_on, c_off = number('-CapacitanceOn (F)'), number('-CapacitanceOff (F)')
    if sram:
        for key in ('-ResistanceOn (ohm)', '-ResistanceOff (ohm)', '-ResistanceOnAtReadVoltage (ohm)',
                    '-ResistanceOffAtReadVoltage (ohm)'):
            ignore(key, 'not used for SRAM')
    elif nvcap:
        sim['mem_type'] = 'capacitive'
        if (c_on is None) != (c_off is None):
            raise ConfigError(f'{path}: set both -CapacitanceOn (F) and -CapacitanceOff (F)')
        if c_on is not None:
            # NeuroSim models the capacitor on/off ratio through a very large resistance (Param.cpp)
            out['resistanceOn'] = 1e20
            out['resistanceOff'] = 1e20 * c_on / c_off
            sim['on_state'], sim['off_state'] = c_on, c_off
        delay = number('-ChargeDelay (ns)')
        if delay is not None:
            out['chargeDelay'] = delay * 1e-9
    else:
        sim['mem_type'] = 'resistive'
        if (r_on is None) != (r_off is None):
            raise ConfigError(f'{path}: set both the on and the off resistance')
        if r_on is not None:
            out['resistanceOn'], out['resistanceOff'] = r_on, r_off
            sim['on_state'], sim['off_state'] = 1 / r_on, 1 / r_off
    if not nvcap:
        for key in ('-CapacitanceOn (F)', '-CapacitanceOff (F)'):
            ignore(key, 'nvCap only')

    # read and write
    mode = get('-ReadMode')
    if mode is not None:
        if str(mode).lower() not in ('current', 'voltage'):
            raise ConfigError(f'{path}: -ReadMode must be current or voltage, got {mode!r}')
        if nvcap and str(mode).lower() == 'current':
            raise ConfigError(f'{path}: nvCap needs -ReadMode: voltage')
        out['currentMode'] = str(mode).lower() == 'current'
    pulse = number('-ReadPulse (ns)')
    if pulse is not None:
        out['readPulseWidth'] = pulse * 1e-9
    if sram:
        ignore('-AccessVoltage (V)', 'not used for SRAM')
    else:
        value = number('-AccessVoltage (V)')
        if value is not None:
            out['accessVoltage'] = value
    value = number('-SetVoltage (V)')
    if value is not None:
        out['writeVoltage'] = value
    ignore('-ReadVoltage (V)', 'NeuroSim fixes the read voltage per technology node for its ADC model; '
                               'set neurosim.readVoltage to override it')
    ignore('-AccessTransistorResistance (ohm)', 'NeuroSim computes it from -AccessCMOSWidth (F), or uses 0.25 x the on resistance')

    unused = [key for key in cell if key not in used]
    if unused:
        notes.append('not modeled by NeuroSim, ignored: ' + ', '.join(unused))
    return out, sim, notes


# ---------------------------------------------------------------------------------------------------------------------
# Config files

def load_config(path):
    """Load a config file. Returns (simulation, neurosim, notes) with all derived values filled in."""
    try:
        with open(path) as f:
            config = json.load(f)
    except OSError as e:
        raise ConfigError(f'cannot read config file {path}: {e}')
    except json.JSONDecodeError as e:
        raise ConfigError(f'{path}: {e}')
    if not isinstance(config, dict):
        raise ConfigError(f'{path}: the top level must be a JSON object')
    for key in config:
        if key not in SECTIONS and not key.startswith('_'):
            raise ConfigError(f'{path}: unknown section {key!r}, expected {SECTIONS}')

    user_sim = {k: v for k, v in config.get('simulation', {}).items() if not k.startswith('_')}
    for key, value in user_sim.items():
        if key not in SIMULATION_DEFAULTS:
            raise ConfigError(f'{path}: unknown simulation parameter {key!r}')
        _check_type(key, value, SIMULATION_DEFAULTS[key])
    neurosim = {k: v for k, v in config.get('neurosim', {}).items() if not k.startswith('_')}
    simulation = dict(SIMULATION_DEFAULTS, **user_sim)
    notes = []

    cell_path = config.get('cell')
    if cell_path:
        cell_neurosim, cell_sim, notes = translate_cell(read_cell(cell_path), cell_path, neurosim)
        for key, value in cell_neurosim.items():
            _merge(neurosim, 'neurosim', key, value, f'the cell file {cell_path}')
        for key, value in cell_sim.items():
            _merge(user_sim, 'simulation', key, value, f'the cell file {cell_path}')
            simulation[key] = value

    sub_array = simulation['sub_array']
    if len(sub_array) != 2 or not all(isinstance(n, int) for n in sub_array):
        raise ConfigError(f'{path}: simulation.sub_array must be [rows, columns], got {sub_array!r}')
    if simulation['mem_type'] not in ('resistive', 'capacitive'):
        raise ConfigError(f'{path}: simulation.mem_type must be resistive or capacitive')

    derived = [('synapseBit', simulation['weight_precision'], 'simulation.weight_precision'),
               ('numBitInput', simulation['input_precision'], 'simulation.input_precision'),
               ('numRowSubArray', sub_array[0], 'simulation.sub_array'),
               ('numColSubArray', sub_array[1], 'simulation.sub_array'),
               ('numRowParallel', simulation['parallel_read'], 'simulation.parallel_read'),
               ('cellBit', simulation['bitcell'], 'simulation.bitcell'),
               ('levelOutput', 2 ** simulation['adc_precision'], 'simulation.adc_precision')]
    if simulation['mem_type'] == 'capacitive':
        derived.append(('memcelltype', 4, 'simulation.mem_type'))
    for key, value, source in derived:
        _merge(neurosim, 'neurosim', key, value, source)

    if simulation['mem_type'] == 'resistive' and neurosim.get('memcelltype') == 4:
        raise ConfigError(f'{path}: nvCap (memcelltype 4) needs simulation.mem_type "capacitive"')
    if neurosim.get('memcelltype') == 1 and simulation['bitcell'] != 1:
        raise ConfigError(f'{path}: SRAM cells store 1 bit, set simulation.bitcell to 1')
    if simulation['dac_precision'] != 1:
        notes.append('NeuroSim models 1-bit inputs per cycle; simulation.dac_precision only affects the accuracy simulation')
    return simulation, neurosim, notes


def write_neurosim_config(neurosim, path):
    with open(path, 'w') as f:
        json.dump(neurosim, f, indent=4)
        f.write('\n')


def check_neurosim_config(simulator, path):
    """Let NeuroSim validate the config before the (long) inference run."""
    result = subprocess.run([simulator, '--config', path, '--check-config'], capture_output=True, text=True)
    if result.returncode != 0:
        raise ConfigError(f'NeuroSim rejected {path}:\n{result.stdout}{result.stderr}')


if __name__ == '__main__':
    # print the resolved NeuroSim parameters of a config, e.g. to run ./NeuroSIM/main --config by hand
    import sys
    if len(sys.argv) != 2:
        sys.exit(f'usage: python {sys.argv[0]} <config.json>')
    try:
        _, resolved, resolved_notes = load_config(sys.argv[1])
    except ConfigError as e:
        sys.exit(f'ERROR: {e}')
    for note in resolved_notes:
        print('note:', note, file=sys.stderr)
    print(json.dumps(resolved, indent=4))
