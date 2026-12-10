param(
    [Parameter(Mandatory)][string]$Assembly,
    [Parameter(Mandatory)][string]$Literals,
    [Parameter(Mandatory)][string]$Destination
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$cecil = Join-Path $repo 'Tools/BepInEx/BepInEx.Core/bin/Release/netstandard2.0/Mono.Cecil.dll'
Add-Type -Path $cecil
$targets = Get-Content -Raw -Encoding UTF8 -LiteralPath $Literals | ConvertFrom-Json
if ($targets.Count -ne 4 -or (Test-Path -LiteralPath $Destination)) { throw 'Unexpected managed-text input or existing output' }
$sites = @(
    @{ Token=100663538; Offset=28 },
    @{ Token=100663925; Offset=64 },
    @{ Token=100663925; Offset=160 },
    @{ Token=100663789; Offset=78 }
)
$definition = [Mono.Cecil.AssemblyDefinition]::ReadAssembly((Resolve-Path -LiteralPath $Assembly).Path)
try {
    for ($index = 0; $index -lt $sites.Count; $index++) {
        $site = $sites[$index]
        $target = $targets[$index]
        $method = $definition.MainModule.LookupToken([int]$site.Token)
        $instruction = $method.Body.Instructions | Where-Object Offset -eq $site.Offset
        if ($instruction.OpCode.Code -ne 'Ldstr' -or $instruction.Operand -cne $target.source) {
            throw "Managed literal changed at token $($site.Token) offset $($site.Offset)"
        }
        $site.TypeName = $method.DeclaringType.FullName
        $site.MethodName = $method.FullName
        $instruction.Operand = [string]$target.target
    }
    $definition.Write([IO.Path]::GetFullPath($Destination))
} finally {
    $definition.Dispose()
}
$verified = [Mono.Cecil.AssemblyDefinition]::ReadAssembly([IO.Path]::GetFullPath($Destination))
try {
    for ($index = 0; $index -lt $sites.Count; $index++) {
        $site = $sites[$index]
        $type = $verified.MainModule.GetType($site.TypeName)
        $method = $type.Methods | Where-Object FullName -CEQ $site.MethodName
        $instruction = $method.Body.Instructions | Where-Object Offset -eq $site.Offset
        if ($instruction.OpCode.Code -ne 'Ldstr' -or $instruction.Operand -cne $targets[$index].target) {
            throw "Managed literal changed during serialization at token $($site.Token) offset $($site.Offset)"
        }
    }
} finally {
    $verified.Dispose()
}
