# Stop Freefall buddy from starting when you sign in.
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Freefall buddy.lnk'
if (Test-Path $link) { Remove-Item $link; "Removed: $link" } else { "Not in startup." }
