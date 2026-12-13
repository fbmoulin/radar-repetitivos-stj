// Testes da regra de frescor (SPEC-RADAR-001, seção 3). Rodar: node --test tests/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const frescor = createRequire(import.meta.url)('../frescor.js');

const AGORA = new Date('2026-12-12T12:00:00Z');
const horasAtras = (h) => new Date(AGORA - h * 36e5).toISOString();
const meta = (over = {}) => ({
  atualizado_em: horasAtras(2),
  base_stj: '2026-12-11T17:28:26.760264',
  ultima_tentativa: { em: horasAtras(2), status: 'ok', detalhe: '0 mudança(s)' },
  ...over
});

test('verificação de 40 h atrás gera aviso "robô"', () => {
  const r = frescor(meta({ ultima_tentativa: { em: horasAtras(40), status: 'ok' } }), AGORA);
  assert.equal(r.verificacaoVelha, true);
  assert.deepEqual(r.avisos.map((a) => a.tipo), ['robo']);
  assert.match(r.avisos[0].texto, /^O robô não verifica a base do STJ desde \d{2}\/\d{2}\/\d{4}\. Os dados podem estar desatualizados\.$/);
  assert.match(r.avisos[0].texto, /10\/12\/2026/);
});

test('verificação de 30 h atrás não gera aviso', () => {
  const r = frescor(meta({ ultima_tentativa: { em: horasAtras(30), status: 'ok' } }), AGORA);
  assert.equal(r.verificacaoVelha, false);
  assert.deepEqual(r.avisos, []);
});

test('base_stj de 8 dias gera aviso "base do STJ"', () => {
  const r = frescor(meta({ base_stj: '2026-12-04T09:00:00' }), AGORA);
  assert.equal(r.baseVelha, true);
  assert.deepEqual(r.avisos.map((a) => a.tipo), ['base']);
  assert.equal(r.avisos[0].texto, 'A base do STJ não é atualizada desde 04/12/2026.');
});

test('base_stj de 6 dias não gera aviso', () => {
  const r = frescor(meta({ base_stj: '2026-12-06T09:00:00' }), AGORA);
  assert.equal(r.baseVelha, false);
});

test('atualizado_em de 15 dias com verificação de hoje não gera aviso (R3.3)', () => {
  const r = frescor(meta({ atualizado_em: horasAtras(15 * 24) }), AGORA);
  assert.deepEqual(r.avisos, []);
});

test('os dois avisos juntos, robô primeiro', () => {
  const r = frescor(meta({ base_stj: '2026-11-01', ultima_tentativa: { em: horasAtras(72), status: 'bloqueado' } }), AGORA);
  assert.deepEqual(r.avisos.map((a) => a.tipo), ['robo', 'base']);
});

test('meta vazio ou datas inválidas não quebram nem avisam', () => {
  assert.deepEqual(frescor({}, AGORA).avisos, []);
  assert.deepEqual(frescor(null, AGORA).avisos, []);
  assert.deepEqual(frescor({ base_stj: 'xx', ultima_tentativa: { em: 'yy' } }, AGORA).avisos, []);
});

test('aceita agora como texto ISO (uso no vigia)', () => {
  const r = frescor(meta({ ultima_tentativa: { em: horasAtras(40) } }), AGORA.toISOString());
  assert.equal(r.verificacaoVelha, true);
  assert.equal(r.horasSemVerificar, 40);
});
