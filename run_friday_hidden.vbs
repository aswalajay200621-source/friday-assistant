Dim shell, fso, desktopPath, batPath
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' Attempt to find start_friday.bat on the Desktop (local or OneDrive)
desktopPath = shell.SpecialFolders("Desktop")
batPath = desktopPath & "\start_friday.bat"

If Not fso.FileExists(batPath) Then
    Dim userProfile
    userProfile = shell.ExpandEnvironmentStrings("%USERPROFILE%")
    batPath = userProfile & "\OneDrive\Desktop\start_friday.bat"
    
    If Not fso.FileExists(batPath) Then
        ' Fallback to project root's run_friday.bat
        batPath = shell.CurrentDirectory & "\run_friday.bat"
    End If
End If

shell.Run Chr(34) & batPath & Chr(34), 0, False

Set fso = Nothing
Set shell = Nothing
