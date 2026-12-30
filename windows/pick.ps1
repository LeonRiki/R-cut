Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Multiselect = $true
$dialog.RestoreDirectory = $true
if ($dialog.ShowDialog() -eq 'OK') {
    $dialog.FileNames | ForEach-Object { [Console]::WriteLine($_) }
}
$dialog.Dispose()
