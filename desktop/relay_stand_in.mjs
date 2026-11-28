// Test stand-in for relay.ps1 (no Windows PowerShell here): the same line protocol, in Node.
//   node desktop/relay_stand_in.mjs ws://127.0.0.1:PORT/devtools/browser/ID
import { createInterface } from 'node:readline';

const ws = new WebSocket(process.argv[2]);
ws.binaryType = 'arraybuffer';
ws.onopen = () => {
  process.stdout.write('#ready\n');
  const rl = createInterface({ input: process.stdin });
  rl.on('line', (line) => { if (line) ws.send(line); });
  rl.on('close', () => { ws.close(); process.exit(0); });
};
ws.onmessage = (ev) => {
  const bytes = typeof ev.data === 'string' ? Buffer.from(ev.data, 'utf8') : Buffer.from(ev.data);
  process.stdout.write(bytes.toString('base64') + '\n');
};
ws.onclose = () => process.exit(0);
ws.onerror = (e) => { process.stderr.write('relay: ' + (e.message || 'socket error') + '\n'); process.exit(1); };
