import { getRoot, getSnapshot, types } from "mobx-state-tree";
import {
  CommentCheck,
  CommentRed,
  LsAnnotation,
  LsBanSquare,
  LsSparkSquare,
  LsStarSquare,
  LsThumbsDown,
  LsThumbsUp,
} from "../../assets/icons";
import * as CellViews from "../../components/CellViews";
import { normalizeCellAlias } from "../../components/CellViews";
import { all } from "../../utils/utils";
import { StringOrNumberID } from "../types";

export const ViewColumnType = types.enumeration([
  "String",
  "Number",
  "Boolean",
  "Datetime",
  "List",
  "Image",
  "Audio",
  "AudioPlus",
  "Video",
  "Text",
  "HyperText",
  "TimeSeries",
  "Unknown",
]);

const typeShortMap = {
  String: "str",
  Number: "num",
  Boolean: "bool",
  Datetime: "date",
  Image: "img",
  Audio: "aud",
  AudioPlus: "aud",
  Video: "vid",
  Text: "txt",
  HyperText: "html",
  TimeSeries: "ts",
};

export const ViewColumnTypeShort = (type) => typeShortMap[type] || "str";

const typeNameMap = {
  String: "字符串",
  Number: "数值",
  Boolean: "Boolean",
  Datetime: "日期时间",
  Image: "图片",
  Audio: "音频",
  AudioPlus: "高级音频",
  Video: "视频",
  Text: "文本",
  HyperText: "超文本",
  TimeSeries: "时间序列",
};

export const ViewColumnTypeName = (type) => typeNameMap[type] || "String";

const COLUMN_TITLE_MAP = {
  "ID": "ID",
  "Inner ID": "内部 ID",
  "Completed": "已完成",
  "Annotations": "标注数",
  "Cancelled": "已取消",
  "Canceled": "已取消",
  "Predictions": "预测数",
  "Annotated by": "标注人",
  "Annotation results": "标注结果",
  "Annotation IDs": "标注 ID",
  "Tasks": "任务",
  "Created at": "创建时间",
  "Updated at": "更新时间",
  "Lead time": "消耗时间",
  "Lead Time": "消耗时间",
  "Updated by": "更新人",
  "Prediction score": "预测得分",
  "Prediction results": "预标注结果",
  "Prediction model versions": "预测模型版本",
  "Prediction model version": "预测模型版本",
  "Upload filename": "上传文件名",
  "Storage filename": "存储文件名",
  "Drafts": "草稿",
  "data": "数据",
  "video": "视频",
};

export const translateTitle = (title) => COLUMN_TITLE_MAP[title] ?? title;

export const TabColumn = types
  .model("ViewColumn", {
    id: StringOrNumberID,
    title: types.string,
    alias: types.string,
    type: types.optional(ViewColumnType, "String"),
    displayType: types.optional(types.maybeNull(ViewColumnType), null),
    defaultHidden: types.optional(types.boolean, false),
    parent: types.maybeNull(types.late(() => types.reference(TabColumn))),
    children: types.maybeNull(types.array(types.late(() => types.reference(TabColumn)))),
    target: types.enumeration(["tasks", "annotations"]),
    orderable: types.optional(types.boolean, true),
    help: types.maybeNull(types.string),
  })
  .views((self) => ({
    get translatedTitle() {
      return translateTitle(self.title);
    },

    get hidden() {
      if (self.children) {
        return all(self.children, (c) => c.hidden);
      }
      return self.parentView?.hiddenColumns.hasColumn(self) ?? (self.parent.hidden || false);
    },

    get parentView() {
      return getRoot(self).viewsStore.selected;
    },

    get key() {
      return self.id;
    },

    get accessor() {
      return (data) => {
        if (!self.parent) {
          const value = data[self.alias];

          return typeof value === "object" ? null : value;
        }

        try {
          const value = data?.[self.parent.alias]?.[self.alias];

          return value ?? null;
        } catch {
          console.log("Error generating accessor", {
            id: self.alias,
            parent: self.parent?.alias,
            data,
            snapshot: getSnapshot(self),
          });
          return data[self.alias];
        }
      };
    },

    get renderer() {
      return ({ value }) => {
        return value?.toString() ?? null;
      };
    },

    get canOrder() {
      return self.orderable && !self.children && !getRoot(self).isLabeling;
    },

    get order() {
      return self.parentView.currentOrder[self.id];
    },

    get currentType() {
      const displayType = self.parentView?.columnsDisplayType?.get(self.id);

      return displayType ?? self.type;
    },

    get asField() {
      const result = [];

      if (self.children) {
        const childColumns = [].concat(...self.children.map((subColumn) => subColumn.asField));

        result.push(...childColumns);
      } else {
        result.push({
          ...self,
          id: self.key,
          title: self.translatedTitle,
          accessor: self.accessor,
          hidden: self.hidden,
          original: self,
          currentType: self.currentType,
          width: self.width,
        });
      }

      return result;
    },

    get icon() {
      switch (self.alias) {
        case "total_annotations":
          return <LsAnnotation width="20" height="20" style={{ color: "#617ADA" }} />;
        case "cancelled_annotations":
          return <LsBanSquare width="20" height="20" style={{ color: "#DD0000" }} />;
        case "total_predictions":
          return <LsSparkSquare width="20" height="20" style={{ color: "#944BFF" }} />;
        case "reviews_accepted":
          return <LsThumbsUp width="20" height="20" style={{ color: "#2AA000" }} />;
        case "reviews_rejected":
          return <LsThumbsDown width="20" height="20" style={{ color: "#DD0000" }} />;
        case "ground_truth":
          return <LsStarSquare width="20" height="20" style={{ color: "#FFB700" }} />;
        case "comment_count":
          return <CommentCheck width="20" height="20" style={{ color: "#FFB700" }} />;
        case "unresolved_comment_count":
          return <CommentRed width="20" height="20" style={{ color: "#FFB700" }} />;
        default:
          return null;
      }
    },

    get readableType() {
      return ViewColumnTypeShort(self.currentType);
    },

    get width() {
      return self.parentView?.columnsWidth?.get(self.id) ?? null;
    },

    get filterable() {
      const cellView = CellViews[self.type] ?? CellViews[normalizeCellAlias(self.alias)];

      return cellView?.filterable !== false;
    },
  }))
  .actions((self) => ({
    toggleVisibility() {
      self.parentView.toggleColumn(self);
    },

    setType(type) {
      self.parentView.setColumnDisplayType(self.id, type);
      self.parentView.save();
    },

    setWidth(width) {
      const view = self.parentView;

      view.setColumnWidth(self.id, width ?? null);
      view.save();
    },

    resetWidth() {
      self.parentView.setColumnWidth(self.id, null);
      self.parentView.save();
    },
  }));
