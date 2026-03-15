import { FF_DEV_3350 } from "../../utils/feature-flags";
import type { SettingsProperties } from "./types";

export default {
  videoDrawOutside: {
    description: "允许在视频边界外绘制",
    defaultValue: false,
    type: "boolean",
    ff: FF_DEV_3350,
  },
  videoHopSize: {
    description: "视频跳转步长（跳进帧数）",
    defaultValue: 10,
    type: "number",
  },
} as SettingsProperties;
