// The crash dump card (web/support-dump.js): sizes, the markup with and without kept dumps, escaping.
import assert from 'node:assert/strict';
import { bytes, dumpsHtml } from '../web/support-dump.js';

assert.equal(bytes(500), '500 B');
assert.equal(bytes(2048), '2 kB');
assert.equal(bytes(2.5 * 1048576), '2.5 MB');
const none = dumpsHtml({ dumps: [] });
assert.match(none, /No crash dump kept here yet/);
assert.match(none, /data-act="fetch"/);
assert.match(none, /what the machine keeps after a crash/);
assert.match(none, /nothing is written there/);
const list = dumpsHtml({ dumps: [{ name: 'core-dump-20261118-101500.zip.bin', size_bytes: 1500000, saved_at_utc: '2026-11-18T10:15:00Z' }, { name: 'core-dump-20261117-101500.bin', size_bytes: 900, saved_at_utc: '2026-11-17T10:15:00Z' }] }, new Date('2026-11-18T12:00:00Z'));
assert.match(list, /2 kept here/);
assert.match(list, /href="\/api\/machine\/core-dumps\/download\/core-dump-20261118-101500\.zip\.bin"/);
assert.match(list, /1\.4 MB/);
assert.match(list, /900 B/);
assert.equal((list.match(/data-act="delete"/g) || []).length, 2);
const evil = dumpsHtml({ dumps: [{ name: '"><img src=x onerror=alert(1)>', size_bytes: 1, saved_at_utc: 'x' }] });
assert.ok(!evil.includes('<img'), 'a name is escaped');
console.log('support dump card: ok');
