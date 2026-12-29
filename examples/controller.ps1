# Independent .NET client for the normal and lost_receipt examples.
$ErrorActionPreference = 'Stop'
$client = New-Object System.Net.Sockets.TcpClient
try {
    $client.Connect('127.0.0.1', 15020)
    $stream = $client.GetStream()
    $stream.ReadTimeout = 3000
    function Invoke-TransferFrame([byte[]]$request, [int]$length) {
        $stream.Write($request, 0, $request.Length)
        $reply = New-Object byte[] $length
        $pos = 0
        while ($pos -lt $length) {
            $size = $stream.Read($reply, $pos, $length - $pos)
            if ($size -eq 0) { throw 'Missing reply' }
            $pos += $size
        }
        if ($reply[1] -ne $request[1] -or $reply[7] -ne $request[7]) { throw 'Response mismatch' }
        return $reply
    }
    $phase = 0
    foreach ($tick in 0..10) {
        $tx = 2 * $tick
        $data = Invoke-TransferFrame @(0,$tx,0,0,0,6,1,3,0,0,0,11) 31
        $r = foreach ($offset in 0..10) { 256 * $data[9+2*$offset] + $data[10+2*$offset] }
        if ($r[0] -ne $tick) { throw 'Unexpected tick' }
        $cmd = 0
        if ($phase -lt 3) {
            if ($tick -ge 8) { $cmd = 4 }
            elseif ($r[7]) {
                if ($r[9]) { $cmd = 5 }
                elseif ($r[8] -or ($phase -and !$r[2])) { $cmd = 4 }
                elseif (!$phase -and $r[2] -and $r[3]) {
                    if ($r[5]) { $cmd = 4 } else { $cmd = 1 }
                }
                elseif ($phase -eq 1 -and $r[4] -eq $r[1]) { $cmd = 2 }
                elseif ($phase -eq 2 -and $r[5] -and $r[6] -eq $r[1]) { $cmd = 3 }
            }
        }
        if ($cmd) { $phase = $cmd }
        $null = Invoke-TransferFrame @(0,($tx+1),0,0,0,11,1,16,0,100,0,2,4,0,$tick,0,$cmd) 12
    }
    Write-Output "Terminal code $phase"
} finally {
    $client.Dispose()
}
