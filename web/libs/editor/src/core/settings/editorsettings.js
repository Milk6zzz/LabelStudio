export default {
  enableHotkeys: {
    newUI: {
      title: "标注快捷键",
      description: "启用后，可以使用快捷键快速选择标签。",
    },
    description: "启用标注快捷键",
    onChangeEvent: "toggleHotkeys",
    defaultValue: true,
  },
  enableTooltips: {
    newUI: {
      title: "在工具提示上显示快捷键",
      description: "在工具栏和操作按钮的悬停提示中显示快捷键。",
    },
    description: "显示快捷键工具提示",
    onChangeEvent: "toggleTooltips",
    checked: "",
    defaultValue: false,
  },
  enableLabelTooltips: {
    newUI: {
      title: "在标签上显示快捷键",
      description: "在标注界面的标签栏中直接显示对应的按键绑定",
    },
    description: "显示标签快捷键工具提示",
    onChangeEvent: "toggleLabelTooltips",
    defaultValue: true,
  },
  showLabels: {
    newUI: {
      title: "显示区域标签",
      description: "显示区域标签名称",
    },
    description: "在区域内显示标签",
    onChangeEvent: "toggleShowLabels",
    defaultValue: false,
  },
  continuousLabeling: {
    newUI: {
      title: "创建区域后保持标签选中状态",
      description: "允许您使用当前选中的标签连续创建多个标注区域，无需反复点击标签。",
    },
    description: "创建区域后保持标签选中状态",
    onChangeEvent: "toggleContinuousLabeling",
    defaultValue: false,
  },
  selectAfterCreate: {
    newUI: {
      title: "创建区域后自动选中",
      description: "在完成一个新区域的绘制后，系统会自动将其切换为选中状态。",
    },
    description: "创建后选中区域",
    onChangeEvent: "toggleSelectAfterCreate",
    defaultValue: false,
  },
  showLineNumbers: {
    newUI: {
      tags: "文本标签",
      title: "显示行号",
      description: "用于识别并引用文档中的特定文本行",
    },
    description: "为文本显示行号",
    onChangeEvent: "toggleShowLineNumbers",
    defaultValue: false,
  },
  preserveSelectedTool: {
    newUI: {
      tags: "图像标签",
      title: "保持选中的工具",
      description: "在不同任务之间保持选中的工具",
    },
    description: "记住选中的工具",
    onChangeEvent: "togglepreserveSelectedTool",
    defaultValue: true,
  },
  enableSmoothing: {
    newUI: {
      tags: "图像标签",
      title: "缩放时像素平滑处理（图片标签组件专用）",
      description: "在放大查看图片时，对像素进行平滑化处理以减少锯齿感",
    },
    description: "缩放时启用图像平滑",
    onChangeEvent: "toggleSmoothing",
    defaultValue: true,
  },
};
