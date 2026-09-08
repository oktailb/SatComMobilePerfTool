# Configuration
$ServeurPublic = "89.187.160.1"
$Duration = 10
$ArgumentsUDP = @("-c", $ServeurPublic,        "-u", "-b", "1000M", "-t", $Duration, "--json")
$ArgumentsTCP = @("-c", $ServeurPublic,              "-b", "1000M", "-t", $Duration, "--json")
$ArgumentsUDPR = @("-c", $ServeurPublic, "-R", "-u", "-b", "1000M", "-t", $Duration, "--json")
$ArgumentsTCPR = @("-c", $ServeurPublic, "-R",       "-b", "1000M", "-t", $Duration, "--json")
$DossierArchive = "benches"
$BenchName = "TEST" 

Write-Host "Demarrage du bench $BenchName ..."  -ForegroundColor Green

# S'assurer que le dossier existe
if (!(Test-Path $DossierArchive)) { New-Item -ItemType Directory -Path $DossierArchive }

# 1. Capturer le résultat JSON d'iperf3
$IperfResultRaw = .\iperf3.exe @ArgumentsUDP | ConvertFrom-Json

# 2. Créer un objet d'archive personnalisé dans PowerShell
$Archive = [PSCustomObject]@{
    DateTest        = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    CommandeLabel   = "iperf3.exe $( $Arguments -join ' ' )"
    MachineDeTest   = $env:COMPUTERNAME
    ResultatsIperf  = $IperfResultRaw
}

# 3. Sauvegarder le tout dans un fichier JSON complet
$NomFichier = Join-Path $DossierArchive "$BenchName_UDP_Profile_$(Get-Date -Format 'yyyyMMdd_HHmmss').json"
$Archive | ConvertTo-Json -Depth 10 | Out-File $NomFichier

Write-Host "Test archivé avec succès dans : $NomFichier" -ForegroundColor Green

# 1. Capturer le résultat JSON d'iperf3
$IperfResultRaw = .\iperf3.exe @ArgumentsTCP | ConvertFrom-Json

# 2. Créer un objet d'archive personnalisé dans PowerShell
$Archive = [PSCustomObject]@{
    DateTest        = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    CommandeLabel   = "iperf3.exe $( $Arguments -join ' ' )"
    MachineDeTest   = $env:COMPUTERNAME
    ResultatsIperf  = $IperfResultRaw
}

# 3. Sauvegarder le tout dans un fichier JSON complet
$NomFichier = Join-Path $DossierArchive "$BenchName_TCP_Profile_$(Get-Date -Format 'yyyyMMdd_HHmmss').json"
$Archive | ConvertTo-Json -Depth 10 | Out-File $NomFichier

Write-Host "Test archivé avec succès dans : $NomFichier" -ForegroundColor Green

# Reversed way now

# 1. Capturer le résultat JSON d'iperf3
$IperfResultRaw = .\iperf3.exe @ArgumentsUDPR | ConvertFrom-Json

# 2. Créer un objet d'archive personnalisé dans PowerShell
$Archive = [PSCustomObject]@{
    DateTest        = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    CommandeLabel   = "iperf3.exe $( $Arguments -join ' ' )"
    MachineDeTest   = $env:COMPUTERNAME
    ResultatsIperf  = $IperfResultRaw
}

# 3. Sauvegarder le tout dans un fichier JSON complet
$NomFichier = Join-Path $DossierArchive "$BenchName_Revese_UDP_Profile_$(Get-Date -Format 'yyyyMMdd_HHmmss').json"
$Archive | ConvertTo-Json -Depth 10 | Out-File $NomFichier

Write-Host "Test archivé avec succès dans : $NomFichier" -ForegroundColor Green

# 1. Capturer le résultat JSON d'iperf3
$IperfResultRaw = .\iperf3.exe @ArgumentsTCPR | ConvertFrom-Json

# 2. Créer un objet d'archive personnalisé dans PowerShell
$Archive = [PSCustomObject]@{
    DateTest        = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    CommandeLabel   = "iperf3.exe $( $Arguments -join ' ' )"
    MachineDeTest   = $env:COMPUTERNAME
    ResultatsIperf  = $IperfResultRaw
}

# 3. Sauvegarder le tout dans un fichier JSON complet
$NomFichier = Join-Path $DossierArchive "$BenchName_Reverse_TCP_Profile_$(Get-Date -Format 'yyyyMMdd_HHmmss').json"
$Archive | ConvertTo-Json -Depth 10 | Out-File $NomFichier

Write-Host "Test archivé avec succès dans : $NomFichier" -ForegroundColor Green