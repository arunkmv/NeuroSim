import argparse
import os
import torch
import torch.utils.data
import torch.nn as nn
from datetime import datetime
from subprocess import call
from pytorch_quantization.utils import misc, hook
from quantize import quantize_model, evaluate
from dataset import get_imagenet, get_cifar10, get_cifar100
from neurosim_config import load_config, check_neurosim_config, ConfigError

def parse_args():
    parser = argparse.ArgumentParser()
    # vgg8 (cifar10) software baseline: 89.66%
    # resnet18 (cifar100) software baseline: 75.59%
    # resnet50 (imagenet) software baseline (quantized): 80.012% (79.972%)
    parser.add_argument('--dataset', default='cifar10', help='cifar10|cifar100|imagenet')
    parser.add_argument('--model', default='vgg8', help='vgg8|DenseNet40|resnet18|resnet50|swin_t')
    parser.add_argument('--data_path', default='./datasets/', help='path to saved datasets')
    parser.add_argument('--model_path', default='./models/', help='path to saved models')
    parser.add_argument('--test_name', default='test', help='test name')

    parser.add_argument('--mode', default='TensorRT', help='Quantization mode, only TensorRT supported for now')
    parser.add_argument('--gpu', default=0, type=int, help='GPU id to use. Only single GPU support for now')
    parser.add_argument('--batch_size', type=int, default=400, help='input batch size for inference (default: 64)')
    parser.add_argument('--calib_batch_size', type=int, default=128, help='input batch size for calibrating quantization (default: 128)')
    parser.add_argument('--seed', type=int, default=1234, help='random seed (default: 1)')
    parser.add_argument('--logdir', default='log/default', help='folder to save to the log')

    # Hardware parameters
    # If you do not want to consider hardware effects, set hardware=0
    parser.add_argument('--hardware',type=int, default=1, help='run hardware inference simulation')
    parser.add_argument('--ppa', type=int, default=1, help='run power, performance, and area analysis (C++)')
    parser.add_argument('--num_batches', type=int, default=-1, help='number of batches to run in hardware inference simulation, -1 for full dataset')
    # all other hardware parameters (subarray, precisions, device, noise, drift, NeuroSim) are set in the config file
    parser.add_argument('--config', type=str, default='./config/default.json', help='hardware configuration (JSON), see config/default.json')

    # TensorRT quantization parameters
    parser.add_argument("--input_calib_method",  type=str, default='max', help='histogram or max')
    parser.add_argument("--weight_calib_method", type=str, default='max', help='histogram or max')
    parser.add_argument("--adc_calib_method",    type=str, default='max', help='histogram or max')
    parser.add_argument("--input_axis", type=int,  default=None, help='axis to quantize (e.g. 0 for batch, 1 for channel, 2 for height, 3 for width)')
    parser.add_argument("--weight_axis", type=int, default=0, help='axis to quantize (e.g. 0 for batch, 1 for channel, 2 for height, 3 for width)')
    parser.add_argument("--adc_axis",    type=int, default=None, help='axis to quantize (e.g. 0 for batch, 1 for channel, 2 for height, 3 for width)')
    parser.add_argument("--adc_quant_method", type=str, default='scale')
    parser.add_argument("--optimize_adc",type=int, default=0)
    parser.add_argument("--adc_enable",type=int, default=1)
    
    args = parser.parse_args()

    # Load the hardware configuration: the simulation parameters become attributes of args,
    # the NeuroSim parameters are written to the trace directory by hook.make_records
    try:
        simulation, args.neurosim, args.config_notes = load_config(args.config)
    except ConfigError as e:
        parser.error(str(e))
    for key, value in simulation.items():
        setattr(args, key, value)
    return args


def main():

    args = parse_args()
 
    torch.cuda.set_device(args.gpu)
    device = torch.device(f"cuda:{args.gpu}")
    
    current_time = datetime.now().strftime('%Y_%m_%d_%H_%M_%S_%f')
    args.logdir = os.path.join(os.path.dirname(__file__), args.logdir)
    misc.logger.init(args.logdir, 'test_log_' + current_time)

    misc.logger.info("=================FLAGS==================")
    for key, value in vars(args).items():
        misc.logger.info(f"{key}: {value}")
    misc.logger.info("========================================")
    for note in args.config_notes:
        misc.logger.info(f"config note: {note}")

    args.logger = misc.logger.info

    print(f"Running in-memory computing functional simulation of {args.model} on {args.dataset} dataset...")
    #torch.cuda.set_device(args.gpu)
    torch.manual_seed(args.seed)

    criterion = nn.CrossEntropyLoss()
    args.data_path += args.dataset + '/'

    if args.dataset == 'imagenet':
        data_loader_quant = get_imagenet(args.calib_batch_size, args.data_path, train=True, val=False, sample=True, model=args.model)
        data_loader_test = get_imagenet(args.batch_size, args.data_path, train=False, val=True, sample=True, model=args.model)
    elif args.dataset == 'cifar100':
        data_loader_quant = get_cifar100(args.calib_batch_size, args.data_path, train=True, val=False)
        data_loader_test = get_cifar100(args.batch_size, args.data_path, train=False, val=True)
    elif args.dataset == 'cifar10':
        data_loader_quant = get_cifar10(args.calib_batch_size, args.data_path, train=True, val=False)
        data_loader_test = get_cifar10(args.batch_size, args.data_path, train=False, val=True)

    if args.num_batches == -1:
        args.num_batches = len(data_loader_test)

    # Create layer_record directory, NetWork.csv and the NeuroSim config
    hook.make_records(args)
    if args.ppa:
        # catch config errors now rather than after the inference run
        if os.path.exists(hook.neurosim_executable()):
            try:
                check_neurosim_config(hook.neurosim_executable(), hook.neurosim_config_path(args))
            except ConfigError as e:
                raise SystemExit(f"ERROR: {e}")
        else:
            misc.logger.info(f"WARNING: {hook.neurosim_executable()} not found, build it with make in NeuroSIM/")
    args.hook = True
    args.write_network = True

    model = quantize_model(args, criterion, data_loader_quant, data_loader_test)
    
    args.logger("Running inference with detailed hardware simulation...")

    model = model.to(device)

    accuracy = evaluate(model, args, criterion, data_loader_test, num_batches=args.num_batches, print_freq=1)

    # Uncomment to write outputs to a file
    # with open(f'results/{args.model}/accuracy/{args.test_name}.csv', 'a') as f:
    #    f.write(f'{args.output_noise},{accuracy}\n')
    #    f.write(f'{accuracy}\n')

    if args.ppa:
        print(" --- Hardware Properties --- ")
        print("subArray size: ")
        print(args.sub_array)
        print("parallel read: ")
        print(args.parallel_read)
        print("ADC precision: ")
        print(args.adc_precision)
        print("cell precision: ")
        print(args.bitcell)
        print("on/off ratio: ")
        print(args.on_state / args.off_state)

    # modified to be able to execute under windows
        trace_command = f"./layer_record_{args.model}/trace_command.sh"
        if os.name == "nt":
            bash_executable = r"C:\msys64\usr\bin\bash.exe"
            env = os.environ.copy()
            env["PATH"] = r"C:\msys64\ucrt64\bin;C:\msys64\usr\bin;" + env.get("PATH", "")
            call([bash_executable, trace_command], env=env)
        else:
            call(["/bin/bash", trace_command])

if __name__ == '__main__':
    main()
