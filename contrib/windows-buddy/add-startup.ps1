# Start Freefall buddy when you sign in to Windows (a shortcut in your Startup folder).
# Remove it again with remove-startup.ps1, or delete "Freefall buddy" from shell:startup.
$startup = [Environment]::GetFolderPath('Startup')
$link = Join-Path $startup 'Freefall buddy.lnk'
$shell = New-Object -ComObject WScript.Shell
$s = $shell.CreateShortcut($link)
$s.TargetPath = 'C:\Users\nextr\.freefall\venv\Scripts\pythonw.exe'   # no console window
$s.Arguments = '-I "C:\Users\nextr\.freefall\buddy.py" --live --quiet'
$s.WorkingDirectory = 'C:\Users\nextr\.freefall'
$s.Description = 'Freefall buddy: voice assistant orb (log: C:\Users\nextr\.freefall\buddy.log)'
$s.Save()
"Added: $link"
"Arguments: $($s.Arguments)"
