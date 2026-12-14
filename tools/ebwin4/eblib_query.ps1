param(
    [Parameter(Mandatory=$true)][string]$Mdx,
    [Parameter(Mandatory=$true)][string]$Word,
    [int]$Method = 2,
    [int]$Max = 10,
    [string]$EblibPath = "",
    [switch]$TitlesOnly
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $EblibPath) {
    if ($env:EBWIN4_HOME) {
        $EblibPath = Join-Path $env:EBWIN4_HOME 'EBLibCLR.dll'
    } else {
        $EblibPath = 'D:\MySoftware\EBWin4\EBLibCLR.dll'
    }
}
if (-not (Test-Path -LiteralPath $EblibPath)) {
    throw "EBLibCLR.dll not found: $EblibPath (set EBWIN4_HOME or pass -EblibPath)"
}
$asm = [Reflection.Assembly]::LoadFrom($EblibPath)
$d = New-Object EBLibCLR.Dictionary
$d.InitializeDictionary()
$d.ClearGroup()
$null = $d.AddDictionary($Mdx, 0)
$null = $d.SelectDictionary(0)
$null = $d.SelectSearchMethod($Method)
$n = $d.SearchWord($Word)
$count = $d.GetCount()
$items = @()
for ($i = 0; $i -lt [Math]::Min($count, $Max); $i++) {
    $null = $d.SelectItem($i)
    $entry = [ordered]@{
        index = $i
        title = $d.GetTitle()
        rowid = $d.GetRowId($i)
        page = $d.GetPage()
        offs = $d.GetOffs()
    }
    if (-not $TitlesOnly) {
        $entry.text = $d.GetText()
    }
    $items += $entry
}
$result = [ordered]@{
    mdx = $Mdx
    word = $Word
    dictionary = $d.GetDictionaryName(0)
    search = $n
    count = $count
    items = $items
}
$d.FinalizeDictionary()
$result | ConvertTo-Json -Depth 6 -Compress
