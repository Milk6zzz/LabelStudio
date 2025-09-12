# this file is for test only!
import copy
import json

import numpy as np
from torch.utils.data import DataLoader

from trainer import _set_device
from utils import factory
from utils.data_manager import DataManager
from torchvision import transforms


if __name__ == '__main__':
    config_path = r'./exps/hongkong.json'
    with open(config_path) as f:
        args = json.load(f)

    data_manager = DataManager(
        args["dataset"],
        args["shuffle"],
        args["seed"],
        args["init_cls"],
        args["increment"],
        args,
    )

    _set_device(args)
    device = copy.deepcopy(args["device"])
    seed_list = copy.deepcopy(args["seed"])
    for seed in seed_list:
        args["seed"] = seed
        args["device"] = device
    args["nb_classes"] = data_manager.nb_classes  # update args
    args["nb_tasks"] = data_manager.nb_tasks
    print("device： in args", args["device"])
    # print("_______________________________________________________________")
    model = factory.get_model(args["model_name"], args)

    print("device in model：", next(model._network.parameters()).device)
    model._network.to("cuda:0")
    print("device in ,model after resing force：", next(model._network.parameters()).device)
    model_path = r"./saved_models/mymodel"
    model = model.load_checkpoint(model_path, 2, "cuda:0")
    # print("_______________________________________________________________")

    # total_classes = model._known_classes + data_manager.get_task_size(model._cur_task)
    total_classes = model._known_classes
    # img_path = r"C:\Users\陈瑞达\Desktop\Mxt7\data\gz\1 (3).jpg"
    # imgs = [img_path]
    # total_classes = 4
    test_dataset = data_manager.get_dataset(np.arange(0, total_classes), source="test", mode="test")
    # print(test_dataset.labels)
    # print(test_dataset.images)
    # for _, (_, inputs, targets) in enumerate(test_dataset):
    #     print(inputs.size())
    #     print(targets)
    # exit()
    test_loader = DataLoader(test_dataset, batch_size=model.batch_size, shuffle=False, num_workers=8)
    # model.load_data_only(data_manager)
    # print("_______________________________________________________________")
    # print(model._network.fc.in_features)
    # print(model._network.fc.out_features)
    # print(model._network.feature_dim)
    # print(model._network._cur_task)
    # print(model._total_classes)
    # print("_______________________________________________________________")

    list_pred, list_true = model._eval_cnn(test_loader)
    print(list_pred)
    print(list_true)
# use https://github.com/HumanSignal/label-studio-ml-backend/tree/master/label_studio_ml/examples/ as refersen