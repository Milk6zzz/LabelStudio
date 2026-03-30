import { inject, observer } from "mobx-react";
import React, { useState, useMemo } from "react";
import { Button } from "./Button/Button";
import { Checkbox } from "@humansignal/ui";
import { Dropdown } from "./Dropdown/Dropdown";
import { Menu } from "./Menu/Menu";
import { Tooltip } from "./Tooltip/Tooltip";
import { Elem } from "../../utils/bem";
import Input from "./Input/Input";

const injector = inject(({ store }) => {
  return {
    columns: Array.from(store.currentView?.targetColumns ?? []),
  };
});

const FieldsMenu = observer(({ columns, WrapperComponent, onClick, onReset, selected, resetTitle, searchable, searchPlaceholder }) => {
  const [searchQuery, setSearchQuery] = useState("");

  const filteredColumns = useMemo(() => {
    if (!searchable || !searchQuery) return columns;
    
    return columns.filter((col) => {
      // Check if column title matches
      if (col.title && col.title.toLowerCase().includes(searchQuery.toLowerCase())) {
        return true;
      }
      // Check if column key matches
      if (col.key && col.key.toLowerCase().includes(searchQuery.toLowerCase())) {
        return true;
      }
      return false;
    });
  }, [columns, searchable, searchQuery]);

  const MenuItem = (col, onClick) => {
    return (
      <Menu.Item key={col.key} name={col.key} onClick={onClick}>
        {WrapperComponent && col.wra !== false ? (
          <WrapperComponent column={col}>{col.translatedTitle ?? col.title}</WrapperComponent>
        ) : (
          col.translatedTitle ?? col.title
        )}
      </Menu.Item>
    );
  };

  return (
    <>
      {searchable && (
        <div style={{ padding: "8px" }}>
          <Input
            placeholder={searchPlaceholder || "搜索..."}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => e.stopPropagation()}
            autoFocus
          />
        </div>
      )}
      <Menu size="small" selectedKeys={selected ? [selected] : ["none"]} closeDropdownOnItemClick={false}>
        {onReset &&
          MenuItem(
            {
              key: "none",
              title: resetTitle ?? "默认",
              wrap: false,
            },
            onReset,
          )}

        {filteredColumns.map((col) => {
          if (col.children) {
            return (
              <Menu.Group key={col.key} title={col.translatedTitle ?? col.title}>
                {col.children.map((col) => MenuItem(col, () => onClick?.(col)))}
              </Menu.Group>
            );
          }
          if (!col.parent) {
            return MenuItem(col, () => onClick?.(col));
          }

          return null;
        })}
      </Menu>
    </>
  );
});

export const FieldsButton = injector(
  ({
    columns,
    size,
    style,
    wrapper,
    title,
    icon,
    className,
    trailingIcon,
    onClick,
    onReset,
    resetTitle,
    filter,
    selected,
    tooltip,
    tooltipTheme = "dark",
    openUpwardForShortViewport = true,
    searchable = true,
    searchPlaceholder = "搜索...",
  }) => {
    const content = [];

    if (title) content.push(<React.Fragment key="f-button-title">{title}</React.Fragment>);

    const renderButton = () => {
      return (
        <Button size={size} icon={icon} extra={trailingIcon} style={style} className={className}>
          {content.length ? content : null}
        </Button>
      );
    };

    return (
      <Dropdown.Trigger
        content={
          <FieldsMenu
            columns={filter ? columns.filter(filter) : columns}
            WrapperComponent={wrapper}
            onClick={onClick}
            onReset={onReset}
            selected={selected}
            resetTitle={resetTitle}
            searchable={searchable}
            searchPlaceholder={searchPlaceholder}
          />
        }
        style={{
          maxHeight: 280,
          overflow: "auto",
        }}
        openUpwardForShortViewport={openUpwardForShortViewport}
      >
        {tooltip ? (
          <Elem name={"field-button"} style={{ zIndex: 1000 }}>
            <Tooltip title={tooltip} theme={tooltipTheme}>
              {renderButton()}
            </Tooltip>
          </Elem>
        ) : (
          renderButton()
        )}
      </Dropdown.Trigger>
    );
  },
);

FieldsButton.Checkbox = observer(({ column, children }) => {
  return (
    <Checkbox
      size="small"
      checked={!column.hidden}
      onChange={column.toggleVisibility}
      style={{ width: "100%", height: "100%" }}
    >
      {children}
    </Checkbox>
  );
});
