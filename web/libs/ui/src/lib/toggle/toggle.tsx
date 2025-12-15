import type { InputHTMLAttributes, ReactNode } from "react";
import { Checkbox, type CheckboxProps } from "../checkbox/checkbox";
import { Label } from "../label/label";

type ToggleLabelSize = "small" | "large" | "normal";

interface ToggleLabelProps {
  size?: ToggleLabelSize;
  className?: string;
  placement?: "right" | "left";
  description?: string;
  required?: boolean;
  flat?: boolean;
  style?: any;
}

export interface ToggleProps extends Omit<CheckboxProps, "type"> {
  label?: string;
  labelProps?: ToggleLabelProps;
  children?: ReactNode;
}

export const Toggle = ({ label, labelProps, children, ...checkboxProps }: ToggleProps) => {
  const { size = "small", ...restLabelProps } = labelProps ?? {};

  // 我们的 Label 只支持 small/large，没有 normal，这里把 normal 映射成 undefined（使用默认样式）
  const mappedSize = size === "normal" ? undefined : size;

  if (!label) {
    return <Checkbox {...checkboxProps}>{children}</Checkbox>;
  }

  return (
    <Label text={label} size={mappedSize as any} {...restLabelProps}>
      <Checkbox {...checkboxProps}>{children}</Checkbox>
    </Label>
  );
};


