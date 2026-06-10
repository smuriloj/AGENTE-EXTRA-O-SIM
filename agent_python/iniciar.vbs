' =============================================================================
'  EXTRATOR CNC v6.5c - Iniciar SEM janela CMD
' =============================================================================
'  Este VBScript executa o agente usando pythonw (modo windowed)
'  Resultado: ZERO janela preta. Apenas a GUI do tkinter aparece.
'
'  DUPLO-CLIQUE neste arquivo para iniciar o Extrator CNC.
' =============================================================================

Set objShell = CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

' Pegar diretorio do script
strScriptDir = objFSO.GetParentFolderName(WScript.ScriptFullName)

' Mudar para o diretorio do script
objShell.CurrentDirectory = strScriptDir

' Verificar se run_agent.py existe
If Not objFSO.FileExists(strScriptDir & "\run_agent.py") Then
    MsgBox "Arquivo run_agent.py nao encontrado!" & vbCrLf & _
           "Verifique se os arquivos estao completos.", _
           vbCritical, "Extrator CNC - ERRO"
    WScript.Quit 1
End If

' Verificar se .env existe - se nao, copiar do .env.example
If Not objFSO.FileExists(strScriptDir & "\.env") Then
    If objFSO.FileExists(strScriptDir & "\.env.example") Then
        objFSO.CopyFile strScriptDir & "\.env.example", strScriptDir & "\.env"
    End If
End If

' Tentar encontrar pythonw.exe (Python sem console)
' Primeiro tentar pythonw diretamente
Dim pythonCmd
pythonCmd = ""

' Verificar pythonw no PATH
Dim returnCode
On Error Resume Next
returnCode = objShell.Run("pythonw --version", 0, True)
If Err.Number = 0 And returnCode = 0 Then
    pythonCmd = "pythonw"
End If
On Error GoTo 0

' Se nao encontrou pythonw, tentar python com /B
If pythonCmd = "" Then
    On Error Resume Next
    returnCode = objShell.Run("python --version", 0, True)
    If Err.Number = 0 And returnCode = 0 Then
        pythonCmd = "python"
    End If
    On Error GoTo 0
End If

' Se nao encontrou nenhum Python
If pythonCmd = "" Then
    MsgBox "Python nao encontrado!" & vbCrLf & vbCrLf & _
           "Instale o Python em:" & vbCrLf & _
           "https://www.python.org/downloads/" & vbCrLf & vbCrLf & _
           "Marque 'Add Python to PATH' durante a instalacao.", _
           vbCritical, "Extrator CNC - ERRO"
    WScript.Quit 1
End If

' Executar run_agent.py SEM janela CMD (0 = vbHide)
' Se pythonw: ja nao mostra console
' Se python: vbHide esconde a janela
If pythonCmd = "pythonw" Then
    ' pythonw ja nao cria console window
    objShell.Run "pythonw """ & strScriptDir & "\run_agent.py""", 0, False
Else
    ' python com janela escondida
    objShell.Run "python """ & strScriptDir & "\run_agent.py""", 0, False
End If
