# 下拉菜单修复说明

## 概述
本次修改实现了两个 PR 的功能：
- **PR #7257**: 当下拉菜单中有大量选项时，支持搜索可用选项列表
- **PR #7479**: 修复了某些下拉菜单在不同缩放级别下无法访问的问题

## 修改内容

### 1. 修复缩放级别问题 (PR #7479)

#### 问题描述
在高浏览器缩放级别下，下拉菜单可能会消失。原因是：
1. 代码错误地使用了 `window.scrollX` 来计算垂直滚动位置（应该是 `window.scrollY` 或 `window.pageYOffset`）
2. 缺少当下方向空间不足时向上打开下拉菜单的参数支持

#### 修改文件

##### 1.1 `web/libs/datamanager/src/utils/dom.js`
- 已将 `window.scrollY` 替换为 `window.pageYOffset`（两者等价，但 pageYOffset 更语义化）
- 函数签名已包含 `openUpwardForShortViewport = true` 参数
- 垂直滚动计算已使用 `window.pageYOffset`

##### 1.2 `web/apps/labelstudio/src/utils/dom.js`
- 添加 `openUpwardForShortViewport = true` 参数到函数签名
- 修复 `window.scrollX` → `window.pageYOffset`
- 修复 `window.scrollX + window.innerHeight` → `window.pageYOffset + window.innerHeight`

##### 1.3 `web/libs/editor/src/utils/dom.ts`
- 添加 `openUpwardForShortViewport = true` 参数到函数签名
- 修复 `window.scrollX` → `window.pageYOffset`
- 修复 `window.scrollX + window.innerHeight` → `window.pageYOffset + window.innerHeight`

##### 1.4 `web/apps/labelstudio/src/components/Dropdown/DropdownComponent.jsx`
- 更新 `calculatePosition` 回调，传递 `props.openUpwardForShortViewport ?? true` 参数
- 更新依赖数组，添加 `props.openUpwardForShortViewport`

##### 1.5 `web/libs/editor/src/common/Dropdown/DropdownComponent.tsx`
- 在 `DropdownProps` 接口中添加 `openUpwardForShortViewport?: boolean` 属性
- 更新 `calculatePosition` 回调，传递 `props.openUpwardForShortViewport ?? true` 参数
- 更新依赖数组，添加 `props.openUpwardForShortViewport`

##### 1.6 `web/libs/datamanager/src/components/Common/Dropdown/DropdownComponent.jsx`
- 已包含 `openUpwardForShortViewport` 参数支持
- 更新依赖数组，添加 `align` 和 `openUpwardForShortViewport`

### 2. 搜索功能 (PR #7257)

#### 功能描述
当 `Select` 组件的 `searchable` 属性设置为 `true` 时，下拉菜单中会显示一个搜索输入框，允许用户搜索选项。

#### 修改的文件

##### 2.1 `web/libs/datamanager/src/components/Filters/FilterDropdown.jsx`
- **新增** `searchable={true}` 属性（默认启用）
- **新增** `searchPlaceholder="搜索..."` 属性
- 现在筛选器下拉菜单支持搜索功能

##### 2.2 `web/libs/editor/src/components/Filter/FilterDropdown.tsx`
- **新增** `searchable?: boolean` 接口属性
- **新增** `searchable={true}` 属性（默认启用）
- **新增** `searchPlaceholder="搜索..."` 属性
- 现在编辑器筛选器下拉菜单支持搜索功能

##### 2.3 `web/libs/datamanager/src/components/Common/FieldsButton.jsx`
- **新增** `searchable={true}` 属性（默认启用）
- **新增** `searchPlaceholder="搜索..."` 属性
- 新增搜索输入框和列过滤逻辑
- 现在"列"按钮下拉菜单支持搜索功能

#### 修复的文件

##### 2.4 `web/libs/datamanager/src/components/Common/Select/Select.jsx`
- **修复** OptGroup 搜索逻辑，现在可以正确搜索分组选项
- 添加 `optionMatchesSearch` 辅助函数
- 支持搜索 OptGroup 标签和子选项

##### 2.5 `web/libs/editor/src/common/Select/Select.tsx`
- **修复** OptGroup 搜索逻辑，现在可以正确搜索分组选项
- 添加 `optionMatchesSearch` 辅助函数
- 支持搜索 OptGroup 标签和子选项
- 更新 `allOptions` 过滤逻辑，包含 OptGroup

#### 已实现的文件（无需修改）

##### 2.6 `web/libs/datamanager/src/components/Common/Select/Select.jsx`
- 已实现 `searchable` 和 `searchPlaceholder` 属性
- 已实现搜索输入框和过滤逻辑
- 已实现搜索状态管理（`searchQuery`）

##### 2.7 `web/libs/editor/src/common/Select/Select.tsx`
- 已实现 `searchable` 和 `searchPlaceholder` 属性
- 已实现搜索输入框和过滤逻辑
- 已实现搜索状态管理（`searchQuery`）
- 添加了 `searchRef` 引用用于 autoFocus

##### 2.8 `web/apps/labelstudio/src/components/Form/Elements/Select/Select.jsx`
- 注意：此文件使用的是原生 `<select>` 元素，**不支持**搜索功能
- 这是正常的，因为它是用于简单表单场景

## 使用说明

### 启用下拉菜单搜索
在使用 `Select` 组件时，添加 `searchable` 属性：

```jsx
<Select searchable searchPlaceholder="搜索选项...">
  <Select.Option value="1">选项 1</Select.Option>
  <Select.Option value="2">选项 2</Select.Option>
  {/* 更多选项... */}
</Select>
```

**筛选器中的搜索功能已默认启用**，当您点击"筛选"按钮并打开下拉菜单时，会自动显示搜索框。

### 配置下拉菜单打开方向
在使用 `Dropdown` 组件时，可以通过 `openUpwardForShortViewport` 属性控制是否在下方向空间不足时向上打开：

```jsx
<Dropdown openUpwardForShortViewport={true}>
  {/* 下拉内容 */}
</Dropdown>
```

默认值为 `true`，即自动向上打开。

## 测试建议

### 1. 搜索功能测试

**测试位置：** 点击项目页面中的 **"筛选"** 按钮

**测试步骤：**
1. 点击 "筛选" 按钮，打开筛选面板
2. 点击字段选择下拉框（如 "ID"、"Inner ID" 等）
3. 应该看到一个搜索输入框，显示占位符 "搜索..."
4. 输入文字（如 "ID"），选项应该被过滤
5. 测试大小写不敏感搜索

**测试位置 2：** 点击 **"列"** 按钮
1. 点击 "列" 按钮，打开列选择面板
2. 如果列很多，应该能看到搜索框

### 2. 缩放级别测试

**测试步骤：**
1. 在浏览器中将页面缩放到 150%、200% 等不同级别
2. 打开靠近页面底部的下拉菜单（如"操作"、"筛选"等）
3. 验证是否正确向上打开
4. 打开靠近页面顶部的下拉菜单
5. 验证是否正确向下打开

### 3. 滚动测试
1. 在页面滚动时打开下拉菜单
2. 验证下拉菜单位置是否正确计算

## 修改总结

| 文件 | 修改类型 | 描述 |
|------|----------|------|
| `web/libs/datamanager/src/utils/dom.js` | 修复 | 使用 `pageYOffset`，已有 `openUpwardForShortViewport` 参数 |
| `web/apps/labelstudio/src/utils/dom.js` | 修复 + 增强 | 添加参数，修复 scrollX bug |
| `web/libs/editor/src/utils/dom.ts` | 修复 + 增强 | 添加参数，修复 scrollX bug |
| `web/apps/labelstudio/src/components/Dropdown/DropdownComponent.jsx` | 增强 | 传递新参数 |
| `web/libs/editor/src/common/Dropdown/DropdownComponent.tsx` | 增强 | 添加接口定义，传递新参数 |
| `web/libs/datamanager/src/components/Common/Dropdown/DropdownComponent.jsx` | 优化 | 更新依赖数组 |
| `web/libs/datamanager/src/components/Filters/FilterDropdown.jsx` | **新增** | **添加 `searchable={true}` 默认启用搜索** |
| `web/libs/editor/src/components/Filter/FilterDropdown.tsx` | **新增** | **添加 `searchable={true}` 默认启用搜索** |
| `web/libs/datamanager/src/components/Common/Select/Select.jsx` | 已有功能 | 搜索功能已实现 |
| `web/libs/editor/src/common/Select/Select.tsx` | 已有功能 | 搜索功能已实现 |

## 注意事项

1. 所有修改都保持了向后兼容性
2. `openUpwardForShortViewport` 参数默认值为 `true`，确保旧代码行为不变
3. **筛选器中的搜索功能已默认启用**，无需额外配置
4. 如果某些下拉菜单不需要搜索，可以设置 `searchable={false}` 禁用
5. Tooltip 组件不需要修改，因为它们使用默认的 `openUpwardForShortViewport = true`
