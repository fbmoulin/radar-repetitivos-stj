// Vigia de fora (SPEC-RADAR-001, R4.1; decisão RADAR-D3 (a)).
// Lê o data/meta.json publicado e diz se a última verificação do robô passou de
// 36 horas, com a mesma regra da página (frescor.js).
// Uso: node scripts/vigia.mjs <meta.json> [agora-ISO]
// Imprime uma linha JSON {"velha": bool, "texto": "..."} e sai com 0; sai com 2 se
// o arquivo não puder ser lido como JSON.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const frescor = createRequire(import.meta.url)('../frescor.js');
const [caminho, agora] = process.argv.slice(2);
let meta;
try {
  meta = JSON.parse(readFileSync(caminho, 'utf8'));
} catch (e) {
  console.log(JSON.stringify({ velha: true, texto: `Não consegui ler o meta.json publicado (${e.message}).` }));
  process.exit(2);
}
const t = meta.ultima_tentativa || {};
const f = frescor(meta, agora ? new Date(agora) : new Date());
let texto;
if (!t.em) {
  texto = 'O meta.json publicado não tem ultima_tentativa.em.';
} else if (f.verificacaoVelha) {
  texto = `${f.avisos[0].texto} Última tentativa em ${t.em} (${f.horasSemVerificar} h atrás, limite ${frescor.LIMITE_VERIFICACAO_HORAS} h), status ${t.status || '?'}.`;
} else {
  texto = `Verificação recente: ${t.em} (${f.horasSemVerificar} h atrás), status ${t.status || '?'}.`;
}
console.log(JSON.stringify({ velha: !t.em || f.verificacaoVelha, texto }));
