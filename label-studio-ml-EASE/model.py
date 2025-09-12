import json
import urllib.parse
import logging
from PIL import Image
from torchvision import transforms

from label_studio_ml.model import LabelStudioMLBase
from label_studio_ml.response import ModelResponse
from utils import factory


def load_json_file(setting_path):
    with open(setting_path, encoding='utf-8') as data_file:
        param = json.load(data_file)
    return param


def load_model(param, model_path, task_num):
    model = factory.get_model(param["model_name"], param)  # init model network
    model = model.load_checkpoint(model_path, task_num, "cuda:0")  # load old model
    # model._network.to("cuda:0")  # force to cuda by mxt7
    return model


class NewModel(LabelStudioMLBase):
    def __init__(self, **kwargs):
        super(NewModel, self).__init__(**kwargs)
        json_path = r"./exps/hongkong.json"
        param = load_json_file(json_path)
        model_path = r"./saved_models/mymodel"
        self.model = load_model(param, model_path, 2)

    def setup(self):
        self.set("model_version", "EASE:V1")

    def predict(self, tasks, **kwargs) -> ModelResponse:
        predictions = []
        for task in tasks:
            image_path = task['data'].get('image')
            # load images on the server by path
            decoded_string = urllib.parse.unquote(image_path[21:])
            full_path = "./img_data/" + decoded_string
            full_path = rf"{full_path}"
            logging.debug(f"Debug info: model.py>predict decoded path is {decoded_string}")
            logging.debug(f"Debug info: model.py>predict load img from:{full_path}")
            # to the tensor our model needed
            image = Image.open(full_path).convert('RGB')
            transform = transforms.Compose([
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
            model_inputs = transform(image)
            model_inputs = model_inputs.unsqueeze(0)  # batch=1, cause one image per eval
            # start predicting
            predicted_label = self.model.eval_only(model_inputs)[0][0]
            logging.debug(f"Debug info: model.py>predict pred_label for img is:{predicted_label}")
            class_dict = {0: "Guangzhou", 1: "Hongkong", 2: "Shenzhen", 3: "Others"}
            # Structural return body
            predictions.append({
                'result': [{
                    'from_name': 'choice',
                    'to_name': 'image',
                    'type': 'choices',
                    'value': {
                        'choices': [class_dict[int(f"{predicted_label}")]]
                    }}],
                'task_id': task['id']
            })
            logging.debug(f"Debug info: model.py>predict predictions struct is:{predictions}")
        logging.debug(f"Debug info: model.py>predict end")
        return ModelResponse(predictions=predictions)

    def train_with_cl(self, event, data_manager, model):
        if event == "START_TRAINING":
            # Roughly this step
            for task in range(data_manager.nb_tasks):
                model.incremental_train(data_manager)
                model.after_task()
                model.save_checkpoint("./saved_models/my_model")
        else:
            # not write yet
            pass
