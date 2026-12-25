# 只检查本轮 Qt 测试窗口，句柄和进程编号由 Python 驱动提供。
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

function Assert-Observed($Condition, $Message) {
    if (-not $Condition) { throw $Message }
}

$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$WindowHandle)
Assert-Observed ($null -ne $root -and $root.Current.ProcessId -eq $WindowProcess) '窗口进程不匹配'
Assert-Observed ($root.Current.Name -eq '组件库无障碍检查') '测试窗口名称不匹配'
$nodes = $root.FindAll(
    [System.Windows.Automation.TreeScope]::Descendants,
    [System.Windows.Automation.Condition]::TrueCondition
)
$controls = @{}
foreach ($node in $nodes) {
    Assert-Observed ($node.Current.ProcessId -eq $WindowProcess) '发现不属于测试进程的控件'
    $type = $node.Current.ControlType.ProgrammaticName.Replace('ControlType.', '')
    $name = $node.Current.Name
    if ($name) {
        $key = "$type/$name"
        Assert-Observed (-not $controls.ContainsKey($key)) "控件名称重复 $key"
        $controls[$key] = $node
    }
}

function Get-TestControl($Key) {
    Assert-Observed ($controls.ContainsKey($Key)) "缺少控件 $Key"
    $node = $controls[$Key]
    Assert-Observed (-not $node.Current.IsOffscreen) "控件在屏幕外 $Key"
    Assert-Observed (-not $node.Current.BoundingRectangle.IsEmpty) "控件无边界 $Key"
    return $node
}

function Test-InputState($Key, $Enabled = $true) {
    $item = Get-TestControl $Key
    Assert-Observed ($item.Current.IsEnabled -eq $Enabled) "启用状态错误 $Key"
    Assert-Observed ($item.Current.IsKeyboardFocusable) "无法通过键盘聚焦 $Key"
}

function Get-RangeState($Key, $Current, $Maximum, $Step, $ReadOnly) {
    $item = Get-TestControl $Key
    $range = $item.GetCurrentPattern([System.Windows.Automation.RangeValuePattern]::Pattern)
    Assert-Observed ($range.Current.Value -eq $Current) "当前值错误 $Key"
    Assert-Observed ($range.Current.Minimum -eq 0 -and $range.Current.Maximum -eq $Maximum) "范围错误 $Key"
    Assert-Observed ($range.Current.SmallChange -eq $Step) "步长错误 $Key"
    Assert-Observed ($range.Current.IsReadOnly -eq $ReadOnly) "只读状态错误 $Key"
    return $range
}

$inputs = @(
    'Button/操作', 'Button/新增条目', 'CheckBox/通知开关', 'CheckBox/启用', 'Edit/查找',
    'Spinner/满意度', 'Spinner/只读评分', 'Group/时间范围', 'RadioButton/周', 'RadioButton/月',
    'Slider/音量', 'Table/数据表格'
)
foreach ($key in $inputs) { Test-InputState $key }
Test-InputState 'RadioButton/日' $false

$rating = Get-RangeState 'Spinner/满意度' 2.5 5 0.5 $false
$display = Get-RangeState 'Spinner/只读评分' 4 5 1 $true
$volume = Get-RangeState 'Slider/音量' 45 100 1 $false
$week = (Get-TestControl 'RadioButton/周').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
$month = (Get-TestControl 'RadioButton/月').GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
Assert-Observed ($week.Current.IsSelected -and -not $month.Current.IsSelected) '初始单选状态错误'

$table = (Get-TestControl 'Table/数据表格').GetCurrentPattern([System.Windows.Automation.GridPattern]::Pattern)
Assert-Observed ($table.Current.RowCount -eq 2 -and $table.Current.ColumnCount -eq 2) '行列数错误'
$headers = @( (Get-TestControl 'Header/名称').Current.Name, (Get-TestControl 'Header/单位').Current.Name )
$cells = @()
foreach ($row in 0..1) {
    foreach ($column in 0..1) {
        $cell = $table.GetItem($row, $column)
        $address = $cell.GetCurrentPattern([System.Windows.Automation.GridItemPattern]::Pattern)
        Assert-Observed ($address.Current.Row -eq $row -and $address.Current.Column -eq $column) '单元格地址错误'
        $cells += $cell.Current.Name
    }
}
Assert-Observed (($cells -join ',') -eq '电压,伏特,电流,安培') '表格内容或顺序错误'

$notify = (Get-TestControl 'CheckBox/通知开关').GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
$edit = (Get-TestControl 'Edit/查找').GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
$add = (Get-TestControl 'Button/新增条目').GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
Assert-Observed ($notify.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::Off) '通知初始状态错误'
$rating.SetValue(3.7)
$volume.SetValue(67)
$edit.SetValue('样例')
$month.Select()
$notify.Toggle()
$add.Invoke()
# Qt 可能延后派发单选或按钮动作，等待本次状态反映到系统接口。
$timer = [System.Diagnostics.Stopwatch]::StartNew()
do {
    $ready = $month.Current.IsSelected -and -not $week.Current.IsSelected -and
        $notify.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::On -and
        $rating.Current.Value -eq 3.5 -and $volume.Current.Value -eq 67 -and
        $edit.Current.Value -eq '样例'
    if (-not $ready) { Start-Sleep -Milliseconds 30 }
} while (-not $ready -and $timer.ElapsedMilliseconds -lt 3000)
Assert-Observed $ready '调用后状态未按预期更新'
Assert-Observed ($display.Current.Value -eq 4 -and $display.Current.IsReadOnly) '只读评分错误'
[ordered]@{
    controls = $inputs
    disabled = 'RadioButton/日'
    headers = $headers
    cells = $cells
    rating = $rating.Current.Value
    step = $rating.Current.SmallChange
    readonly = $display.Current.IsReadOnly
    selected = '月'
    slider = $volume.Current.Value
    switch = $notify.Current.ToggleState.ToString()
    edit = $edit.Current.Value
} | ConvertTo-Json -Depth 4 -Compress
