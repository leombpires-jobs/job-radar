# Job radar relay (Windows): passes DevTools messages between the app and the browser's socket,
# because the app's page may not open the socket itself.
#   in  (stdin):  one JSON message per line, plain ASCII (the app escapes anything else)
#   out (stdout): '#ready' once connected, then one base64 line per message from the browser,
#                 so the console code page can't mangle job titles with accents
# Stops when the app closes stdin or the browser closes the socket.
# Run as: powershell -NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File relay.ps1 -Url ws://...
param([Parameter(Mandatory = $true)][string]$Url)
$ErrorActionPreference = 'Stop'
$none = [System.Threading.CancellationToken]::None
$utf8 = New-Object System.Text.UTF8Encoding($false)
$stdin = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), $utf8)
$stdout = [Console]::OpenStandardOutput()

function Send-Line([string]$text) {
  $bytes = [System.Text.Encoding]::ASCII.GetBytes($text + "`n")
  $stdout.Write($bytes, 0, $bytes.Length)
  $stdout.Flush()
}

$ws = New-Object System.Net.WebSockets.ClientWebSocket
# the browser is on this computer: never route it through a proxy
$ws.Options.Proxy = $null
$ws.Options.KeepAliveInterval = [TimeSpan]::FromSeconds(30)
$ws.ConnectAsync([Uri]$Url, $none).GetAwaiter().GetResult()
Send-Line '#ready'

$buf = New-Object byte[] 1048576
$msg = New-Object System.IO.MemoryStream
$reading = $stdin.ReadLineAsync()
$receiving = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf), $none)
try {
  while ($true) {
    [void][System.Threading.Tasks.Task]::WaitAny([System.Threading.Tasks.Task[]]@($reading, $receiving), 1000)
    if ($reading.IsCompleted) {
      $line = $reading.GetAwaiter().GetResult()
      if ($null -eq $line) { break }
      if ($line.Length -gt 0) {
        $bytes = $utf8.GetBytes($line)
        $ws.SendAsync([ArraySegment[byte]]::new($bytes), [System.Net.WebSockets.WebSocketMessageType]::Text, $true, $none).GetAwaiter().GetResult()
      }
      $reading = $stdin.ReadLineAsync()
    }
    if ($receiving.IsCompleted) {
      $r = $receiving.GetAwaiter().GetResult()
      if ($r.MessageType -eq [System.Net.WebSockets.WebSocketMessageType]::Close) { break }
      $msg.Write($buf, 0, $r.Count)
      # a big answer comes in several frames: send it on only when it's whole
      if ($r.EndOfMessage) {
        Send-Line ([Convert]::ToBase64String($msg.GetBuffer(), 0, [int]$msg.Length))
        $msg.SetLength(0)
      }
      $receiving = $ws.ReceiveAsync([ArraySegment[byte]]::new($buf), $none)
    }
  }
} finally {
  if ($ws.State -eq [System.Net.WebSockets.WebSocketState]::Open) {
    try { [void]$ws.CloseAsync([System.Net.WebSockets.WebSocketCloseStatus]::NormalClosure, '', $none).Wait(2000) } catch { }
  }
}
