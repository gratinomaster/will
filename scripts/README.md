# Scripts — Univervideo

## `update_univervideo.py`

Atualiza `Univervideo.m3u` a partir das fontes oficiais da Univervideo.
Somente biblioteca padrão do Python 3 (roda em qualquer GitHub Actions).

```bash
python3 scripts/update_univervideo.py              # atualiza a playlist
python3 scripts/update_univervideo.py --dry-run    # mostra sem gravar
python3 scripts/update_univervideo.py --verbose    # detalha cada canal
python3 scripts/update_univervideo.py --no-validate  # não testa os HLS
python3 scripts/update_univervideo.py --verify-only  # só testa a playlist atual
```

`--verify-only` não consulta a API nem grava nada: testa cada URL da playlist
(manifesto + playlist de mídia + segmento), confere os `tvg-logo`, acusa URLs
duplicadas e imprime o resumo. Serve para diagnosticar a playlist publicada.

### Fontes usadas (todas verificadas)

| Fonte | Endpoint |
| --- | --- |
| Canais 24h | `https://prodapi.univervideo.com/streamingview/api/v1/live/stream/list?page=1&limit=100&type=1` |
| Programas agendados | `https://prodapi.univervideo.com/streamingview/api/v1/live/stream/list?page=1&limit=100` |
| Detalhe do canal | `https://prodapi.univervideo.com/streamingview/api/v1/live/watch-stream/<slug>` |
| Página "Ao Vivo" | `https://prodapi.univervideo.com/mediaview/api/v1/pagebuilder/menu?country=BR&lang=pt` e `.../pagebuilder/pages/<pageId>/rows` |
| Logos (tvg-logo) | `new_thumbnail_images` da API servidos por `https://prod-cdn.univervideo.com/` |

Cabeçalhos usados nas chamadas da API: `x-language-code: pt`,
`x-request-type: web`, `Referer`/`Origin: https://www.univervideo.com/`.

Os endpoints acima também foram confirmados nos bundles do site
(`main-*.js` + `chunk-*.js` de `https://www.univervideo.com/`), onde ficam
`streamingviewBaseUrl` e `endpoints.live.{streamList,watchStream,streamById}`.

### Verificação de completude

Para garantir que nenhum canal ao vivo ficasse de fora, além da página
`br-ao-vivo` também foram consultadas as demais páginas do site e as listas da
API — nenhuma trouxe fluxo adicional:

| Fonte consultada | Resultado |
| --- | --- |
| `pagebuilder/pages/<id>/rows` de `br-reunioes` | apenas "Terapia do Amor (20h)" (já na grade) |
| `br-programas` | só episódios/VOD, sem `hls_url` |
| `br-meditacao` | fileira "Meditação ao vivo" vazia; só VOD |
| Home (`br`) | nenhuma URL `.m3u8` em toda a página |
| `live/stream/list?type=0..7` | `type=1` → 5 itens (4 contínuos + 1 programa); `type=3` vazio; os demais → os mesmos 8 programas agendados |
| `br-ao-vivo` (page builder) | 4 fileiras, 13 entradas — é a grade oficial |

### Regras do script

* Nunca grava uma playlist vazia e nunca substitui a atual por falha da API.
* Antes de gravar, o conteúdo passa por uma checagem estrutural (cabeçalho
  `#EXTM3U`, par `#EXTINF`↔URL, títulos e ausência de URLs duplicadas); havendo
  qualquer problema, o arquivo atual permanece intacto.
* Ao reaproveitar dados da playlist anterior (link antigo ou logo), a busca é
  feita primeiro por URL e só depois por nome — e o nome só é usado quando é
  único ou quando o logo confirma o mesmo canal. Assim, títulos repetidos em
  streams distintos nunca herdam URL ou logo um do outro.
* Canais existentes são preservados mesmo quando ficam temporariamente fora do ar.
* Um canal que vem da grade oficial (página "Ao Vivo" ou listas da API) é
  sempre mantido, mesmo que o link não responda agora — o endereço é o do
  próprio site (`[OFICIAL]` no log); nada é descartado por indisponibilidade
  momentânea.
* Entradas antigas que saíram da grade só são removidas quando a descoberta
  oficial está completa (página "Ao Vivo" + as duas listas da API), a falha não
  é temporária e uma **nova verificação, feita após uma pausa, confirma que o
  link não reproduz nada**. Um endereço que ainda entrega segmentos — inclusive
  como gravação já encerrada (`[GRAVADO]`) — é sempre preservado.
* Nada é duplicado: uma entrada por URL e uma por canal (slug). Quando a API
  devolve o mesmo nome oficial para streams distintos (slug diferente), os dois
  são mantidos — os nomes nunca são inventados.
* Todo link vem de fonte oficial (`watch-stream/<slug>` ou a fileira da página
  "Ao Vivo") e é testado no servidor HLS: manifesto + playlist de mídia com
  segmentos. Um fluxo com `#EXT-X-ENDLIST` não é transmissão ao vivo, mas é
  mantido quando é o endereço oficial do canal (o log usa `[GRAVADO]`).
* O teste de segmento percorre as URLs do mais recente para o mais antigo
  (até 4 tentativas): em fluxos rápidos — como a Rede Aleluia, com ~8 s por
  segmento — o primeiro segmento listado já pode ter expirado no CDN enquanto
  o stream segue no ar. Testar apenas o primeiro produzia falso negativo e o
  canal aparecia como "sem sinal" estando no ar.
* Programas agendados fora do horário (HTTP 404/410 ou master sem playlist de
  mídia) entram na playlist com o endereço oficial do site, para funcionarem
  na hora da exibição; o log marca cada um como `[AGENDADO]`.
* URLs antigas de canais já existentes são atualizadas para o endereço oficial
  atual quando a antiga deixa de responder (as URLs dos programas têm data no
  caminho, ex.: `.../tvtemplouniver16121/master.m3u8` = 16/12).
* Falhas transitórias (rede/5xx/429) recebem uma nova tentativa; canais da
  grade oficial nunca saem da playlist por falha temporária.
* Cada `tvg-logo` é conferido (status HTTP + assinatura binária da imagem);
  em falha temporária o logo oficial é mantido.
* Gravação atômica (arquivo temporário + `os.replace`).

### Conteúdo da página "Ao Vivo" (`br-ao-vivo`)

A página é montada pelo page builder em quatro fileiras; a grade muda ao
longo do dia (em 17/12/2026 a grade abriu com 13 entradas — 4 canais 24h e
9 programas — e a playlist tinha 15, porque programas que saíram da grade
continuavam com link reproduzível e foram preservados):

* **Canais Ao Vivo 24h Gratuitos (4):** Canal Jejum, TV Templo, TV Universal,
  Rede Aleluia (Rádio).
* **Reuniões (1):** Terapia do Amor (20h).
* **Programas (7):** Morning Show (7h), Fogo & Poder (11h), Palavra Amiga
  (12h), Live FJU (16h), Caminhada da Fé rumo à Fogueira Santa, Hora dos
  Solteiros (18h), Palavra Amiga (23h).
* **Outros idiomas (2):** Terapia do Amor (20h) — México e EUA (inglês).

A cada execução o script reflete a grade atual: programas que saem dela são
mantidos enquanto o link ainda reproduzir alguma coisa e saem apenas quando
uma nova verificação confirma que não há mais sinal algum.

Os 4 canais contínuos ficam no ar 24h; os programas agendados só têm sinal no
horário de exibição: o detalhe `watch-stream/<slug>` devolve `hls_url: null`
enquanto o programa está fora do ar, e o endereço HLS vem da fileira do page
builder (caminho com a data do dia, ex.: `programas1712` = 17/12). O script
grava esse endereço oficial mesmo antes da exibição — ele passa a responder no
horário — e o atualiza a cada execução.

Títulos oficiais podem se repetir na API porque são streams distintos (slug,
logotipo e URL diferentes), exatamente como aparecem no site:

* **Terapia do Amor (20h)** — transmissão em português (`templo...`), México
  (`mexico-univerlive...`) e EUA/inglês (`eua-univerlive...`).
