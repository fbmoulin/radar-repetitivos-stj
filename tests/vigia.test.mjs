// Testes do vigia de fora (scripts/vigia.mjs). Rodar: node --test tests/*.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT = fileURLToPath(new URL('../scripts/vigia.mjs', import.meta.url));
const AGORA = '2026-12-12T15:07:00Z';

function rodar(meta) {
  const dir = mkdtempSync(join(tmpdir(), 'vigia-'));
  const arq = join(dir, 'meta.json');
  writeFileSync(arq, typeof meta === 'string' ? meta : JSON.stringify(meta));
  try {
    return { codigo: 0, ...JSON.parse(execFileSync('node', [SCRIPT, arq, AGORA], { encoding: 'utf8' })) };
  } catch (e) {
    return { codigo: e.status, ...JSON.parse(e.stdout) };
  }
}

test('verificação de hoje: não alerta', () => {
  const r = rodar({ ultima_tentativa: { em: '2026-12-12T09:24:33+00:00', status: 'ok' } });
  assert.equal(r.velha, false);
  assert.equal(r.codigo, 0);
});

test('verificação de mais de 36 h: alerta e cita a data', () => {
  const r = rodar({ ultima_tentativa: { em: '2026-12-10T09:20:00+00:00', status: 'ok' } });
  assert.equal(r.velha, true);
  assert.match(r.texto, /10\/12\/2026/);
});

test('meta.json sem ultima_tentativa: alerta', () => {
  assert.equal(rodar({ atualizado_em: '2026-12-12T09:00:00+00:00' }).velha, true);
});

test('meta.json ilegível: alerta e sai com 2', () => {
  const r = rodar('<html>não é JSON</html>');
  assert.equal(r.velha, true);
  assert.equal(r.codigo, 2);
});
