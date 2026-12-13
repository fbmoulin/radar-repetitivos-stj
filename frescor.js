/* Regra de frescor dos dados do radar (SPEC-RADAR-001, R3.1 a R3.4).
 *
 * Função pura: recebe o data/meta.json e o instante atual e diz que avisos mostrar.
 * Roda no navegador (window.frescor) e no Node (require), sem dependências, para ser
 * testada em tests/frescor.test.mjs e reaproveitada pelo vigia (.github/workflows/vigia.yml).
 *
 * "Publicado em" (atualizado_em) só muda quando os dados mudam, então a idade dele
 * não diz nada sobre o robô (R3.3). O que importa é:
 *   - ultima_tentativa.em: quando o robô verificou a base pela última vez (R3.1);
 *   - base_stj: quando o STJ atualizou a base (R3.2).
 */
(function (raiz) {
  'use strict';

  const LIMITE_VERIFICACAO_HORAS = 36;
  const LIMITE_BASE_DIAS = 7;
  const HORA = 36e5;

  // base_stj vem sem fuso ("2026-12-11T17:28:26.760264"); tratamos como horário de
  // Brasília. Datas só com o dia viram meio-dia UTC, como no restante da página.
  function lerData(valor) {
    if (!valor) return null;
    let s = String(valor);
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) s += 'T12:00:00Z';
    else if (/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(s)) s += '-03:00';
    const d = new Date(s);
    return isNaN(d) ? null : d;
  }

  function dataBR(d) {
    return d.toLocaleDateString('pt-BR', { timeZone: 'America/Sao_Paulo' });
  }

  function frescor(meta, agora) {
    const m = meta || {};
    const t = m.ultima_tentativa || {};
    const ref = agora instanceof Date ? agora : new Date(agora);
    const verificadoEm = lerData(t.em);
    const baseEm = lerData(m.base_stj);
    const horasSemVerificar = verificadoEm ? (ref - verificadoEm) / HORA : null;
    const diasDaBase = baseEm ? (ref - baseEm) / (24 * HORA) : null;

    const verificacaoVelha = horasSemVerificar != null && horasSemVerificar > LIMITE_VERIFICACAO_HORAS;
    const baseVelha = diasDaBase != null && diasDaBase > LIMITE_BASE_DIAS;

    const avisos = [];
    if (verificacaoVelha) {
      avisos.push({
        tipo: 'robo',
        texto: 'O robô não verifica a base do STJ desde ' + dataBR(verificadoEm) + '. Os dados podem estar desatualizados.'
      });
    }
    if (baseVelha) {
      avisos.push({ tipo: 'base', texto: 'A base do STJ não é atualizada desde ' + dataBR(baseEm) + '.' });
    }
    return {
      avisos,
      verificacaoVelha,
      baseVelha,
      horasSemVerificar: horasSemVerificar == null ? null : Math.round(horasSemVerificar * 10) / 10,
      diasDaBase: diasDaBase == null ? null : Math.round(diasDaBase * 10) / 10
    };
  }

  frescor.LIMITE_VERIFICACAO_HORAS = LIMITE_VERIFICACAO_HORAS;
  frescor.LIMITE_BASE_DIAS = LIMITE_BASE_DIAS;

  if (typeof module !== 'undefined' && module.exports) module.exports = frescor;
  else raiz.frescor = frescor;
})(typeof globalThis !== 'undefined' ? globalThis : this);
