# Start Freefall buddy when you sign in to Windows (a shortcut in your Startup folder).
# Remove it with remove-startup.ps1, or delete "Freefall buddy" from shell:startup.
$root = $PSScriptRoot   # the folder buddy was installed into (normally %USERPROFILE%\.freefall)
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Freefall buddy.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = Join-Path $root 'venv\Scripts\pythonw.exe'   # no console window
$s.Arguments = '-I "' + (Join-Path $root 'buddy.py') + '" --live --quiet'
$s.WorkingDirectory = $root
$s.Description = 'Freefall buddy (log: ' + (Join-Path $root 'buddy.log') + ')'
$s.Save()
"Added to startup: $link"
