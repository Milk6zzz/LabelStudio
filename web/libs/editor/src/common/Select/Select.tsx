import {
  Children,
  cloneElement,
  createContext,
  type CSSProperties,
  type FC,
  type KeyboardEvent,
  type MouseEvent,
  type ReactChild,
  type ChangeEvent,
  type ReactFragment,
  type ReactNode,
  type ReactPortal,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { BemWithSpecifiContext, cn } from "../../utils/bem";
import { shallowEqualArrays } from "shallow-equal";
import { isDefined } from "../../utils/utilities";
import { Dropdown } from "../Dropdown/Dropdown";
import "./Select.scss";
import { FF_DEV_2669, isFF } from "../../utils/feature-flags";

type FoundChild = ReactChild | ReactFragment | ReactPortal;

interface SelectProps {
  placeholder?: ReactNode;
  value?: string | string[];
  defaultValue?: string | string[];
  size?: "normal" | "medium" | "small";
  style?: CSSProperties;
  variant?: "base" | "rounded";
  surface?: "base" | "emphasis";
  multiple?: boolean;
  searchable?: boolean;
  searchPlaceholder?: string;
  renderMultipleSelected?: (value: string[]) => ReactNode;
  tabIndex?: number;
  onChange?: (newValue?: string | string[]) => void;
  dataTestid?: string;
}

interface SelectComponent<T> extends FC<T> {
  Option: FC;
  OptGroup: FC;
}

interface SelectContextProps {
  multiple?: boolean;
  focused?: string | boolean | null;
  currentValue?: string | string[] | null;
  setCurrentValue: (value?: string | string[]) => void;
}

const SelectContext = createContext<SelectContextProps>({
  multiple: false,
  focused: false,
  currentValue: [],
  setCurrentValue() {},
});

const { Block, Elem } = BemWithSpecifiContext();

const findSelectedChild = (children: ReactNode, value?: string | string[]): FoundChild | null => {
  return Children.toArray(children).reduce<FoundChild | null>((res, child) => {
    if (res !== null) return res;

    const { type, props } = child as any;

    if (type.displayName === "Select.Option") {
      if (props.value === value) {
        res = child;
      } else if (Array.isArray(value) && value.length === 1) {
        res = findSelectedChild(children, value[0]);
      }
    } else if (type.displayName === "Select.OptGroup") {
      res = findSelectedChild(props.children, value);
    }

    return res;
  }, null);
};

export const Select: SelectComponent<SelectProps> = ({
  value,
  defaultValue,
  size,
  children,
  style,
  multiple,
  searchable,
  searchPlaceholder = "Search...",
  renderMultipleSelected,
  onChange,
  variant,
  surface,
  dataTestid,
  tabIndex = 0,
  placeholder = "Select value",
}) => {
  const dropdown = useRef<any>();
  const rootRef = useRef();
  const searchRef = useRef<HTMLInputElement>(null);
  const [currentValue, setCurrentValue] = useState(multiple ? ([] as string[]).concat(value ?? []).flat(10) : value);
  const [focused, setFocused] = useState<string | null>();
  const [searchQuery, setSearchQuery] = useState("");

  const allOptions = Children.toArray(children).filter((child: any) => {
    // toArray is returning incorrect types which don't have type.displayName or props, but the actual child does.
    return (child.type.displayName === "Select.Option" || child.type.displayName === "Select.OptGroup") && !child.props.exclude;
  });

  // Helper function to check if an option matches the search query
  const optionMatchesSearch = (child: any, query: string) => {
    if (!query) return true;
    
    const childType = child.type?.displayName;
    
    // For OptGroup, check if the group label matches or if any child options match
    if (childType === "Select.OptGroup") {
      const groupLabel = String(child.props.label ?? "").toLowerCase();
      if (groupLabel.includes(query.toLowerCase())) return true;
      
      // Check child options
      const childOptions = Children.toArray(child.props.children);
      return childOptions.some((opt: any) => optionMatchesSearch(opt, query));
    }
    
    // For regular Option
    if (childType === "Select.Option") {
      // Try multiple sources for the label
      const children = child.props.children;
      const value = child.props.value;
      
      // Check children (could be string or React element)
      if (typeof children === "string" && children.toLowerCase().includes(query.toLowerCase())) {
        return true;
      }
      
      // Check value prop
      if (value && String(value).toLowerCase().includes(query.toLowerCase())) {
        return true;
      }
      
      // Check title prop
      if (child.props.title && String(child.props.title).toLowerCase().includes(query.toLowerCase())) {
        return true;
      }
      
      return false;
    }
    
    return false;
  };

  const options = searchable && searchQuery
    ? allOptions.filter((child: any) => optionMatchesSearch(child, searchQuery))
    : allOptions;

  const setValue = (newValue?: string | string[]) => {
    let updatedValue: string | string[] | undefined = newValue;

    if (multiple && Array.isArray(currentValue) && newValue) {
      if (!Array.isArray(newValue) && currentValue.includes(newValue)) {
        updatedValue = currentValue.filter((v) => v !== newValue);
      } else {
        updatedValue = [...currentValue, newValue].flat(10);
      }
    }

    setCurrentValue(updatedValue);
    return updatedValue;
  };

  const context: SelectContextProps = {
    currentValue,
    focused,
    multiple,
    setCurrentValue(value) {
      const newValue = setValue(value);

      onChange?.(newValue);

      if (multiple !== true) {
        dropdown.current?.close();
      }
    },
  };

  const selected = useMemo(() => {
    if (isFF(FF_DEV_2669) && multiple && renderMultipleSelected) {
      return renderMultipleSelected(Array.isArray(currentValue) ? currentValue : [currentValue || ""]);
    }
    if (multiple && Array.isArray(currentValue) && currentValue?.length > 1) {
      return <>Multiple values selected</>;
    }

    const foundChild = findSelectedChild(children, defaultValue ?? currentValue) as any;

    const result = foundChild?.props?.children;

    return result ? cloneElement(<>{result}</>) : null;
  }, [currentValue, defaultValue, children, value, renderMultipleSelected]);

  const focusItem = (i?: number) => {
    const child = options[i ?? 0] as any;

    setFocused(child.props.value);
  };

  const focusNext = useCallback(
    (direction) => {
      const selectedIndex = options.findIndex((c: any) => c.props.value === focused);

      let nextIndex = selectedIndex === -1 ? 0 : selectedIndex + direction;

      if (nextIndex >= options.length) {
        nextIndex = 0;
      } else if (nextIndex < 0) {
        nextIndex = options.length - 1;
      }

      focusItem(nextIndex);
    },
    [focused],
  );

  const handleKeyboard = (e: KeyboardEvent) => {
    if (document.activeElement !== rootRef.current) {
      return;
    }

    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      if (dropdown?.current.visible) {
        focusNext(e.key === "ArrowDown" ? 1 : -1);
      } else {
        dropdown.current?.open();
        focusItem();
      }
    } else if ((e.code === "Space" || e.code === "Enter") && isDefined(focused)) {
      context.setCurrentValue(focused);
    }
  };

  useEffect(() => {
    if (multiple && Array.isArray(value) && Array.isArray(currentValue)) {
      if (shallowEqualArrays(value ?? [], currentValue ?? []) === false) {
        context.setCurrentValue(value?.flat?.(10) ?? []);
      }
    } else if (value !== currentValue) {
      context.setCurrentValue(value);
    }
  }, [value, multiple]);

  return (
    <SelectContext.Provider value={context}>
      <Block
        ref={rootRef}
        name="select"
        mod={{ size, surface }}
        style={style}
        tabIndex={tabIndex}
        onKeyDown={handleKeyboard}
      >
        <Dropdown.Trigger
          ref={dropdown}
          className={cn("select", { elem: "dropdown", mod: { variant } }).toClassName()}
          content={
            <>
              {searchable && (
                <Elem name="search">
                  <input
                    ref={searchRef}
                    className={cn("select", { elem: "search-input" }).toClassName()}
                    placeholder={searchPlaceholder}
                    value={searchQuery}
                    onChange={(e: ChangeEvent<HTMLInputElement>) => setSearchQuery(e.target.value)}
                    onClick={(e: MouseEvent<HTMLInputElement>) => e.stopPropagation()}
                    onKeyDown={(e) => e.stopPropagation()}
                    autoFocus
                  />
                </Elem>
              )}
              <Elem name="list">
                {searchable
                  ? options.map((child: any) => cloneElement(child))
                  : children}
              </Elem>
            </>
          }
          onToggle={(visible: boolean) => {
            if (!visible) {
              setFocused(null);
              setSearchQuery("");
            }
          }}
        >
          <Elem name="selected" data-testid={dataTestid}>
            <Elem name="value">{selected ?? placeholder}</Elem>
            <Elem name="icon" />
          </Elem>
        </Dropdown.Trigger>
      </Block>
    </SelectContext.Provider>
  );
};
Select.displayName = "Select";

interface SelectOptionProps {
  value?: string;
  style?: CSSProperties;
  exclude?: boolean;
}

const SelectOption: FC<SelectOptionProps> = ({ value, children, style }) => {
  const { setCurrentValue, multiple, currentValue, focused } = useContext(SelectContext);

  const isSelected = useMemo(() => {
    const option = String(value);

    if (multiple && Array.isArray(currentValue)) {
      return currentValue.map((v) => String(v)).includes(option);
    }
    return option === String(currentValue);
  }, [value, focused, currentValue]);

  const isFocused = useMemo(() => {
    return String(value) === String(focused);
  }, [value, focused]);

  return (
    <Elem
      name="option"
      mod={{
        selected: isSelected,
        focused: isFocused,
      }}
      onClick={(e: MouseEvent<HTMLDivElement>) => {
        e.stopPropagation();
        setCurrentValue(value);
      }}
      style={style}
    >
      {children}
    </Elem>
  );
};

SelectOption.displayName = "Select.Option";

interface SelectioOptGroupProps {
  label?: JSX.Element | string;
  style?: CSSProperties;
}

const SelectOptGroup: FC<SelectioOptGroupProps> = ({ label, children, style }) => {
  return (
    <Elem name="optgroup" style={style}>
      <Elem name="optgroup-label">{label}</Elem>
      <Elem name="optgroup-list">{children}</Elem>
    </Elem>
  );
};

SelectOptGroup.displayName = "Select.OptGroup";

Select.Option = SelectOption;
Select.OptGroup = SelectOptGroup;
