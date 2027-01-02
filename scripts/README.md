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
| "Upcoming" e "recently broadcast" (chamadas da página Live do site) | `https://prodapi.univervideo.com/streamingview/api/v1/live/stream/list?type=2` e `...&type=3` |
| Detalhe do canal | `https://prodapi.univervideo.com/streamingview/api/v1/live/watch-stream/<slug>` |
| Outros canais ao vivo | `https://prodapi.univervideo.com/streamingview/api/v1/live?page=1&limit=100` |
| Página "Ao Vivo" | `https://prodapi.univervideo.com/mediaview/api/v1/pagebuilder/menu?country=BR&lang=pt` e `.../pagebuilder/pages/<pageId>/rows` |
| Logos (tvg-logo) | `new_thumbnail_images` da API servidos por `https://prod-cdn.univervideo.com/` |

O endereço documentado do projeto — `https://www.univervideo.com/pt/br-ao-vivo`
— responde **HTTP 404** desde a reestruturação do site: as rotas do Angular
agora são `live` (componente `LiveComponent`) e `live-streams/:type`, ou seja
a página está em **`https://www.univervideo.com/pt/live`** (200), e o mesmo
conteúdo também responde em `/live`. O `page builder` continua publicando a
página com `slug: br-ao-vivo` (`pageId 6ac2f10694f37355e8e5c860`) nos menus de
todos os países, então a descoberta das fileiras não muda — mas a rota do HTML
muda, e por isso `check_live_routes()` testa as três rotas a cada execução e
registra no log quando a documentada deixa de responder. A página `/pt/live`
não renderiza dados no servidor (nenhum `.m3u8` no HTML): as linhas vêm do
bundle, que chama `listSessions(1, limit)` e `listStreams(type, 1, limit)` —
`type=1` (no ar), `type=2` (upcoming) e `type=3` (recently broadcast).
`listStreams(type=2)` devolve hoje os mesmos itens do endpoint sem `type`, e
`listStreams(type=3)` está vazio; por isso a descoberta passou a consultar os
dois também, registrando de `type=3` apenas o que o CMS ainda publica com
`hls_url` (transmissão encerrada que continua assistível).

As demais páginas do site também são lidas. São **36 páginas** no total,
localizadas pelos menus de 23 códigos de país (Brazil, USA and MX, GLOBAL,
Europe, American Spanish, Africa e Asia):

* **7 páginas de transmissão** — `br-ao-vivo`, `us-lives`, `europe-live`,
  `africa-live`, `asia-live`, `live-events` e **`en-vivo`** (a página da
  Argentina, nome "En Vivo": o slug não contém "live", por isso o nome da
  página entra na detecção). Elas vêm primeiro, definem a ordem exibida no
  site e a completitude da descoberta; a página BR é a principal.
* **29 páginas auxiliares** (Home, Catálogo, Filmes, Séries, Busca) — lidas
  como conferência. Elas publicam fileiras como "Ao vivo", "Eventos ao vivo"
  e "Free Live Channels 24h" e só contribuem com itens que publicam endereço
  HLS: conteúdo sob demanda nunca entra na playlist.

Um mesmo `slug` nunca é repetido — a primeira ocorrência (página Ao Vivo)
prevalece, a página BR tem prioridade na ordem e nos títulos, e o título
oficial em pt (vindo da API) é preferido ao título traduzido de uma página
regional.

A leitura das fileiras é paginada duas vezes (`page` para as fileiras e
`inside_page` para os itens de cada fileira, seguindo o `totalPages` que a
própria fileira declara): sem isso, uma fileira com mais de 50 canais — a de
idiomas, por exemplo — ficaria truncada. O limite de corpo das respostas é
de 8 MB porque a página Home do BR devolve ~1,4 MB de JSON por chamada.

Cabeçalhos usados nas chamadas da API: `x-language-code: pt`,
`x-request-type: web`, `Referer`/`Origin: https://www.univervideo.com/`.

Os endpoints acima também foram confirmados nos bundles do site
(`main-*.js` + `chunk-*.js` de `https://www.univervideo.com/`), onde ficam
`streamingviewBaseUrl` e `endpoints.live.{streamList,watchStream,streamById,sessionList}`.
A confirmação é automática: a cada execução `confirm_site_api()` lê a
página inicial (pega o `apiUrl` de `window.__APP_CONFIG__`), o bundle
principal e os chunks referenciados por ele (até `SITE_BUNDLE_SCAN_LIMIT`)
procurando `streamingview/api/v1` e `pagebuilder`, e registra no log a base
usada pelo site. É diagnóstico — qualquer falha vira apenas aviso e a
atualização continua.

O endpoint `/live` (`sessionList`) é usado pela página Live do site e é a
única fonte oficial que relaciona a **Unifé TV** (`unife-tv`) — canal
geo-restrito que não aparece em `/live/stream/list?type=1`. Seu endereço HLS
(`https://view.dacast.com/.../adaptive.m3u8`) responde com redirecionamento
302 para um host CloudFront; o validador segue o redirecionamento e resolve
variantes/segmentos relativos contra a URL final.

`/live` também foi a fonte da **Palavra Amiga (23h)** (`a-friendly-word-11-pm`,
presente na lista em 19/12/2026 e já fora dela em 20/12/2026): o item vinha
com `publish_status: 4`, `is_scheduled: false`, `hls_url: null` e
`watch-stream` respondendo HTTP 406 ("conteúdo indisponível no momento"), mas
a descrição oficial diz *"A transmissão iniciará às 23h"* — é um programa
agendado, não um canal encerrado. Por isso os itens com `publish_status = 4`
não são mais descartados e, quando nenhuma fonte traz endereço, o script
reaproveita o endereço oficial já registrado na playlist (busca por título ou
por logotipo oficial, só quando a correspondência é única).

Os erros da API são reportados com a mensagem do corpo da resposta (ex.:
`HTTP 406 (This content is currently unavailable or private.)` para
`watch-stream` de um programa fora do horário), então o aviso do log já
explica o motivo sem precisar de nova consulta.

### Verificação de completude

Para garantir que nenhum canal ao vivo ficasse de fora, além da página
`br-ao-vivo` também foram consultadas as demais páginas do site e as listas da
API — nenhuma trouxe fluxo adicional:

| Fonte consultada | Resultado |
| --- | --- |
| `pagebuilder/pages/<id>/rows` de `br-reunioes` | fileira "Reuniões ao vivo" = apenas "Sessão do Descarrego (20h)" (já na grade); "Terapia do Amor" aparece só como episódio VOD (`love-therapy`, sem `watch-stream` e sem `hls_url`) |
| `br-programas` | só episódios/VOD, sem `hls_url` |
| `br-meditacao` | fileira "Meditação ao vivo" vazia; só VOD |
| Home (`br`) | nenhuma URL `.m3u8` em toda a página |
| `live/stream/list?type=0..7` | conferido em 20/12/2026: `type=1` → 5 itens (4 canais contínuos + o programa no ar, "Fala Que Eu Te Escuto (0h45)"); `type=3` vazio; os demais → os mesmos 20 programas agendados |
| `/live` (sessionList) | 26 itens em 20/12/2026: os 5 contínuos (inclui a Unifé TV `unife-tv`) + 21 programas agendados — é a fonte da Unifé TV (HLS válido no CDN Dacast/CloudFront); em 19/12/2026 eram 11 itens e a lista também trazia a Palavra Amiga (23h), que não publicava `hls_url` |
| `br-ao-vivo` (page builder) | 4 fileiras e 25 entradas em 20/12/2026 no BR (6 reuniões + 3 programas + 4 canais 24h + 12 em "Outros idiomas"), 26 com `country=PT` (acrescenta a Unifé TV) — é a grade oficial; em 19/12/2026 havia 9 entradas e em 18/12/2026, 11 |
| Páginas "Ao Vivo" de outras regiões (`us-lives` e `europe-live`, conferidas em 20/12/2026) | subconjunto da grade BR: mesmos slugs e mesmas URLs (só muda o idioma do título) — nenhum canal adicional |
| Varredura das **36 páginas** do site (`menu?country=` de 23 países, conferida em 22/12/2026) | 11 slugs com `hls_url`, todos já na grade: 6 também na página argentina `en-vivo` e 7 nas páginas Home/Catálogo (a `unife-tv` aparece só nas Home quando a página "Ao Vivo" não a lista) — nenhum canal adicional; nenhum item de VOD traz `hls_url`, por isso o filtro das páginas auxiliares é seguro |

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
  oficial está completa (página "Ao Vivo" + as três listas da API, incluindo
  `/live`), a falha não
  é temporária e uma **nova verificação, feita após uma pausa, confirma que o
  link não reproduz nada**. Um endereço que ainda entrega segmentos — inclusive
  como gravação já encerrada (`[GRAVADO]`) — é sempre preservado, e também é
  preservado todo endereço cujo **manifesto HLS continua publicado** (master
  válido respondendo 200): fora do horário de exibição as variantes desse
  master respondem 404 e o fluxo volta a tocar na hora do programa — é o caso
  das versões em outro idioma e dos programas agendados. Só sai da playlist um
  endereço que não responde mais com manifesto HLS (404/410 no master ou
  conteúdo que não é HLS).
* Nada é duplicado: uma entrada por URL normalizada. Dois endereços são o
  mesmo canal quando têm o mesmo slug ou o mesmo título **e o mesmo host** —
  assim o endereço antigo de um canal com data no caminho (ex.:
  `.../programas1712`) é substituído pelo oficial atual (`.../programas1812`)
  sem deixar o canal duplicado, enquanto canais distintos com o título
  oficial repetido ficam em hosts diferentes e **todos são mantidos** (ex.:
  "Terapia do Amor (20h)" em português `index...`, México
  `mexico-univerlive...` e EUA `eua-univerlive...`). Os nomes nunca são
  inventados.
* Quando a playlist atual guarda **vários** endereços oficiais com o mesmo
  título no mesmo host — os três **Encontro com Deus (9h30)** (inglês
  `tsingles...`, espanhol `tsespanhol...`, português `templo20121...`) —,
  nenhum deles é absorvido por outro endereço: cada entrada antiga segue com
  o seu fluxo. Sem essa regra, uma execução em que a API só devolve um dos
  slugs apagaria os demais canais da playlist (era o que acontecia quando a
  lista `/live` encolhia ao fim do dia).
* O CMS **republica** um canal com sufixo numérico no `slug` quando o
  programa muda (caso real: `morning-show-7-am` → `morning-show-7-am-1`,
  ambos "Morning Show (7h)"). As duas publicações do mesmo programa viram
  **uma** entrada — só são unidas quando a base do `slug`, o host e o título
  oficial coincidem e, havendo logotipos diferentes, os dois fluxos são o
  mesmo caminho com a **data trocada** (`same_dated_stream`:
  `.../programas2312/master.m3u8` → `.../programas2412/master.m3u8`). Assim
  nunca se misturam canais diferentes que apenas terminem em números nem
  versões em outros idiomas (ex.: `study-of-the-word-of-god-8-pm` em
  português e `study-of-the-word-of-god-8-pm-1` em espanhol, com
  `templo2312` e `tsespanho2312`, logos e fluxos próprios), ao mesmo tempo
  em que uma publicação diária do mesmo programa não vira uma entrada por
  dia na playlist. Quando nenhum dos dois está no ar, prevalece o endereço
  publicado **hoje** na página "Ao Vivo" (`extra["on_page"]`), que é o que o
  próprio site oferece ao usuário.
* A regra que mantém distintas **várias** entradas antigas com o mesmo
  título+host (os três "Encontro com Deus (9h30)") não se aplica aos fluxos
  com data trocada no caminho: nesse caso a entrada antiga é absorvida pela
  atual, senão a playlist acumularia uma entrada para cada dia do mesmo
  programa (caso real: "Fala Que Eu Te Escuto (0h45)", `programas2312` e
  `programas2412`).
* Itens das páginas regionais que **não** têm endereço HLS e não aparecem em
  nenhuma lista oficial são conteúdo sob demanda (filmes/séries que as
  páginas listam junto com os ao vivo) e nunca entram na playlist nem herdam
  o endereço de um canal pelo título.
* Todo link vem de fonte oficial (`watch-stream/<slug>` ou a fileira da página
  "Ao Vivo") e é testado no servidor HLS: manifesto + playlist de mídia com
  segmentos. Um fluxo com `#EXT-X-ENDLIST` não é transmissão ao vivo, mas é
  mantido quando é o endereço oficial do canal (o log usa `[GRAVADO]`).
* Quando nenhuma fonte oficial traz endereço HLS agora (programa que ainda vai
  ao ar, ex.: **Palavra Amiga (23h)**), o endereço oficial já registrado na
  playlist é reaproveitado — correspondência por título ou logotipo oficial,
  só quando é única. Nada é gerado e nada é removido por o programa ainda não
  ter publicado o fluxo.
* Endereço publicado com erro de digitação no CMS (o caso real é
  `.../tvtemplouniver1912/master.m3u88`, um "8" a mais, no **Morning Show
  (7h)**): o script tenta a variante com os dígitos excedentes removidos e só
  a usa se ela responder como fluxo HLS **ao vivo**. Se as duas responderem
  404 (fluxo ainda não publicado), permanece o endereço oficial do site.
* Dois programas oficiais podem ocupar o mesmo fluxo (em 19/12/2026,
  "Fala Que Eu Te Escuto (0h45)" e "Ensino da fé (9h30)" usavam ambos
  `.../programas1912/master.m3u8`). Como uma entrada por URL, fica o nome do
  programa mais próximo do momento atual (o que está no ar ou o próximo),
  usando o horário oficial de exibição.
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
* `HTTP 400/401/403/405/451` no manifesto não é link morto: é conteúdo
  indisponível **no momento** (ex.: `{"error":"Content is unavailable"}` do
  Dacast quando o canal está fora do ar, restrição geográfica ou
  autenticação). O caso real é a Unifé TV (`view.dacast.com/.../
  adaptive.m3u8`), cujo master responde 200 e a variante devolve 400 fora
  do horário. Agora o validador marca esses status como `transient` +
  `offair`, o canal recebe nova tentativa e **nunca** entra na lista de
  candidatos à poda — antes, um master em 403 (geo-bloqueio visto de um
  runner do GitHub Actions, fora do Brasil) seria tratado como link morto.
  HTTP 404/410 continua sendo "fluxo ainda não publicado" (definitivo),
  que é o que permite a poda de entradas antigas realmente abandonadas.
* Cada `tvg-logo` é conferido (status HTTP + assinatura binária da imagem);
  em falha temporária o logo oficial é mantido.
* Slugs oficiais que **nenhuma** fonte relaciona a um endereço HLS (ex.:
  programa recém-criado no CMS e ainda sem transmissão, e sem endereço
  anterior registrado na playlist) entram no **resumo** da execução como
  `AVISO: N canal(is) oficial(is) sem endereço HLS em nenhuma fonte`,
  com título e `slug`. Antes o canal simplesmente ficava de fora com um
  aviso no meio do log, e a checagem de cobertura — que compara apenas
  endereços — acusava tudo certo; agora uma ausência oficial é visível no
  resumo que o GitHub Actions publica. O canal continua não sendo gravado
  (não há endereço para publicar e nada é inventado) e, se já existir na
  playlist pelo título, nem o aviso aparece.
* Gravação atômica (arquivo temporário + `os.replace`).

### Conteúdo da página "Ao Vivo" (`br-ao-vivo`)

A página é montada pelo page builder; a grade muda ao longo do dia. Em
20/12/2026 a versão BR (`country=BR`) tinha **quatro fileiras e 25 entradas**
(com `country=PT`, 26: a fileira de canais 24h passa a listar também a
**Unifé TV**):

* **Reuniões (6):** Reunião Especial com o Bispo Macedo, Primícias de Deus
  (7h), Encontro com Deus (9h30), Vicio tem Cura (15h), Vigília Pela Sua Alma
  (18h), Inauguração da Catedral do Meio do Mundo.
* **Programas (3):** Fala Que Eu Te Escuto (0h45), Entrelinhas (20h),
  FJU CAST (21h).
* **Canais Ao Vivo 24h Gratuitos (4 no BR):** Canal Jejum, TV Templo,
  TV Universal, Rede Aleluia (Rádio). Com `country=PT` a mesma fileira também
  lista a **Unifé TV** (`unife-tv`), que aparece ainda em `/live`.
* **Outros idiomas (12):** as versões por país do "Encontro com Deus" —
  África do Sul (7h e 10h), França (8h), Países Baixos (10h), Itália (10h),
  Inglaterra, inglês (9h30), espanhol (9h30), Argentina (9h30), Houston (9h),
  México (10h) e Los Angeles (10h).

Em 19/12/2026 a grade tinha 9 entradas (1 reunião + 4 programas + 4 canais
24h, com a fileira "Outros idiomas" vazia) e em 18/12/2026 havia 11 — a grade
anterior também trazia "Sessão do Descarrego (20h)", "Fogo & Poder (11h)",
"Palavra Amiga (12h)", "Jejum Coletivo (7h)", "Morning Show (7h)" e
"Ensino da fé (9h30)".

As versões de **Meditação da Palavra** continuam preservadas enquanto o
manifesto HLS seguir publicado, mesmo estando fora da grade.

Fora da grade, mas disponíveis, ficam as versões em outro idioma da **Terapia
do Amor (20h)** (México e EUA/inglês), preservadas por continuarem com o
manifesto HLS publicado, e as gravações já encerradas que seguem publicadas
(Ensino da fé, Jejum Coletivo, Sessão do Descarrego, Fogo & Poder e
Palavra Amiga (12h)).

A cada execução o script reflete a grade atual: programas que saem dela são
mantidos enquanto o link ainda reproduzir alguma coisa e saem apenas quando
uma nova verificação confirma que não há mais sinal algum.

Os 5 canais contínuos (incluindo a Unifé TV, obtida em `/live`) ficam no ar
24h; os programas agendados só têm sinal no
horário de exibição: o detalhe `watch-stream/<slug>` devolve `hls_url: null`
enquanto o programa está fora do ar, e o endereço HLS vem da fileira do page
builder (caminho com a data do dia, ex.: `programas1712` = 17/12). O script
grava esse endereço oficial mesmo antes da exibição — ele passa a responder no
horário — e o atualiza a cada execução.

Títulos oficiais podem se repetir na API porque são streams distintos (slug,
logotipo e URL diferentes), exatamente como aparecem no site:

* **Terapia do Amor (20h)** — transmissão em português (`templo...`), México
  (`mexico-univerlive...`) e EUA/inglês (`eua-univerlive...`).
* **Encontro com Deus (9h30)** — inglês (`tsingles...`), espanhol
  (`tsespanhol...`) e português (`templo20121...`), todos em
  `index.akamaized.net` mas com slug, logotipo e URL distintos.

São streams diferentes publicados pelo próprio site; cada um vira uma entrada
(distinta em URL), portanto **não** são duplicatas.

### Execução de 20/12/2026 (19h55 UTC)

* `/live` (`sessionList`) devolveu **29 itens** (eram 26 na manhã de
  20/12): 5 canais contínuos + 24 programas agendados. A página `br-ao-vivo`
  (page builder, `country=BR`) tinha **4 fileiras e 20 entradas**.
* Programa novo na grade: **Live FJU (16h)** (`fju-live-4-pm`), que publica o
  mesmo endereço da **FJU CAST (21h)** (`bramd.akamaized.net/.../podcast/
  playlist.m3u8`). Como uma entrada por URL, fica o nome do programa mais
  próximo da hora atual — na execução das 19h55 UTC isso foi a FJU CAST
  (21h = 2026-12-21T00:00Z), enquanto a Live FJU (16h) é
  2026-12-21T19:00Z.
* Fora da grade, mas com `watch-stream` respondendo HTTP 406 (fluxo ainda não
  publicado), seguem os `Encontro com Deus` e o `Vicio tem Cura (15h)`: o
  endereço oficial já registrado é reaproveitado (`[REUSO]`).
* Resultado: **41 canais**, **41 URLs distintas** (0 duplicadas), **41
  tvg-logo oficiais confirmados** (41/41). As 4 URLs antigas substituídas
  (`programas18121`, `programas18122`, `tvtemplouniver18121` e
  `tvtemplo/playlist.m3u8` — caminhos com data de 18/12) pertenciam a
  canais que continuam na playlist com o endereço oficial atual
  (`...2112...`): nenhum canal foi perdido, apenas o endereço foi atualizado.
* O script agora também avisa, no resumo, quando alguma entrada fica sem
  `tvg-logo` (`Canais com tvg-logo: N/M`), sem nunca bloquear a gravação, e
  `--verify-only` não consulta mais a API (testa somente HLS e logos da
  playlist publicada).

### Execução de 21/12/2026 (03h55 UTC)

* `/live` (`sessionList`) devolveu **29 itens**: 5 canais contínuos (Canal
  Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV) + 24
  programas agendados. A página `br-ao-vivo` (`country=BR`) tinha **4
  fileiras e 16 entradas**.
* Os endpoints foram reconfirmados no bundle do site
  (`chunk-BINZ4RWE.js`): `streamingviewBaseUrl` e
  `live.{streamList,watchStream,sessionList}`.
* Resultado: **41 canais**, **41 URLs distintas** (0 duplicadas), **41
  tvg-logo oficiais confirmados** (41/41), **0 falhas temporárias**.
* Na verificação dos links: **5** fluxos HLS ao vivo, **12** gravações
  encerradas ainda reproduzíveis e **24** programas fora do ar/agendados
  com manifesto oficial publicado (todos preservados). Os 8 fluxos fora da
  grade cujo master HLS continua publicado também foram preservados.
* Nenhum canal novo apareceu; a única alteração foi a reordenação de
  `Entrelinhas (20h)` e `FJU CAST (21h)` para refletir a ordem oficial da
  página "Ao Vivo". Nenhum canal foi removido ou duplicado.

### Execução de 21/12/2026 (04h UTC)

* O script passou a ler **todas** as páginas "Ao Vivo" do page builder
  (`br-ao-vivo`, `us-lives` e `europe-live`, localizadas pelos menus de
  `country=BR, PT, US, ES, FR`), e não mais só a página BR. Um mesmo `slug`
  nunca é repetido e a página BR mantém prioridade de ordem e de título; em
  um canal encontrado apenas numa página regional, o título oficial em pt
  (lista da API) é preferido ao título traduzido (`build_channel`).
* Conferência das três páginas: **BR 16 itens**, **US 13** e **ES 13** —
  todas subconjuntos da grade BR, ou seja, nenhum canal adicional. `/live`
  (`sessionList`) seguiu com **29 itens** (5 contínuos + 24 agendados) e
  `stream/list?type=1` com **4**.
* Resultado: **41 canais**, **41 URLs distintas** (0 duplicadas), **41
  tvg-logo oficiais confirmados** (41/41), **0 falhas temporárias**,
  **41/41 canais preservados** da playlist anterior.
* Verificação dos links: **5** fluxos HLS ao vivo (Canal Jejum, TV Templo,
  TV Universal, Rede Aleluia e Unifé TV), **12** gravações encerradas ainda
  reproduzíveis e **24** programas/agendados com manifesto oficial
  publicado (16 fora do horário + 8 com master publicado e variantes em
  404), todos preservados.
* Nenhum canal foi removido nem duplicado; a única diferença em relação à
  execução anterior foi a reordenação de `Entrelinhas (20h)` e
  `FJU CAST (21h)` na ordem da página "Ao Vivo".

### Execução de 21/12/2026 (18h UTC) — cobertura ampliada e correção da mesclagem

* **Todas as regiões do page builder**: além de `br-ao-vivo`, `us-lives` e
  `europe-live`, o script passou a localizar também `africa-live`
  (`country=AO`), `asia-live` (`country=IN`) e `live-events`
  (`country=CA/GLOBAL`) — menus consultados em **23 códigos de país**, com
  deduplicação por `pageId` e um único aviso se algum menu falhar. A
  página BR segue definindo ordem, títulos e completude.
* **Dois canais oficiais que faltavam** entraram na playlist:
  **Corrente dos 70 (10h)** (`chain-of-70-10-am`,
  `.../hls/live/2098925/templo2212/master.m3u8`) e **Inteligência e Fé com
  Renato Cardoso (8h)** (`intelligence-and-faith-with-renato-cardoso-8-am`,
  `.../hls/live/2098925/programas2212/master.m3u8`). Ambos já constavam de
  `stream/list` e da página "Ao Vivo", mas em execuções anteriores a página
  ainda não os publicava e o `watch-stream` respondia HTTP 406.
* **Morning Show (7h)** foi atualizado para o endereço republicado hoje
  (`morning-show-7-am-1` → `.../tvtemplouniver2212/master.m3u8`),
  substituindo a gravação de 20/12 (`.../tvtemplouniver2112`) **na mesma
  entrada** — as duas publicações do mesmo programa não viram duas entradas.
* **Correção importante na mesclagem:** quando a playlist atual tem
  *vários* endereços oficiais com o mesmo título no mesmo host (os três
  **Encontro com Deus (9h30)**), nenhum deles é mais absorvido por outro
  endereço. Antes, uma execução em que `/live` só devolvia um dos slugs
  apagava os dois fluxos restantes da playlist (era assim que 41 canais
  tinham caído para 40). Hoje os três seguem presentes.
* **Guarda contra conteúdo sob demanda**: itens das páginas regionais sem
  `hls_url` e ausentes das listas oficiais não são registrados como canal —
  sem isso, um VOD com título parecido poderia herdar o endereço de um
  canal ao vivo e gerar URL duplicada (o que faria o script recusar a
  gravação).
* Resultado: **42 canais**, **42 URLs distintas** (0 duplicadas), **42
  tvg-logo oficiais confirmados** (42/42), **0 falhas temporárias**,
  **40/40 canais preservados** da playlist anterior + **2 novos**.
* Verificação independente (`--verify-only`): **5** fluxos HLS ao vivo
  (Canal Jejum, TV Templo, TV Universal, Rede Aleluia e Unifé TV), **11**
  gravações encerradas ainda reproduzíveis e **26** fluxos fora do ar agora
  com manifesto oficial publicado (programas agendados e versões em outro
  idioma), **0** falhas temporárias.

### Execução de 22/12/2026 (05h30 UTC)

* Descoberta oficial: **19** canais/programas na página `br-ao-vivo` + API
  (`/live/stream/list?type=1`, `/live/stream/list` e `/live`): **5** canais
  24h (Canal Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé
  TV) e **14** programas agendados.
* **Correção na mesclagem:** programas de mesmo título republicados pelo CMS
  para o dia atual (ex.: **Palavra Amiga (23h)**, `a-friendly-word-11-pm-1`,
  `.../programas22123/master.m3u8`) não são mais substituídos pela gravação
  do dia anterior (`.../programas21122/master.m3u8`) pela regra de "horário
  mais próximo". A escolha por horário continua valendo apenas entre
  programas **diferentes** que dividem o mesmo fluxo (ex.: Live FJU e True
  Podcast em `.../podcast/playlist.m3u8`).
* Resultado: **46 canais**, **46 URLs distintas** (0 duplicadas), **46/46
  tvg-logo oficiais confirmados**, **46/46 canais preservados** da playlist
  anterior. Palavra Amiga (23h) passou a usar o endereço e o logotipo oficiais
  publicados hoje na página "Ao Vivo".
* Verificação dos links: **47** URLs testadas, **5** fluxos HLS ao vivo,
  **11** gravações encerradas ainda reproduzíveis, **9** programas agendados
  fora do ar agora com URL oficial mantida e **21** fluxos com master HLS
  publicado e variantes ainda em 404 (preservados), **0** falhas temporárias.

### Execução de 22/12/2026 (05h35–05h45 UTC) — reanálise e verificação independente

* **Fontes reconfirmadas** sem depender do script: página `br-ao-vivo`
  (page builder, `pageId=6ac2f10694f37355e8e5c860`) com **4 fileiras e 14
  entradas** (2 Reuniões + 8 Programas + 4 canais 24h; fileira "Outros
  idiomas" vazia no país BR); `/live` (`sessionList`) com **19 itens** (5
  contínuos + 14 agendados); `/live/stream/list?type=1` com **4 itens**.
  Os endpoints foram localizados novamente no bundle do site
  (`chunk-BINZ4RWE.js`: `live.{streamList,watchStream,sessionList,streamById}`
  = `/live/stream/list`, `/live/watch-stream`, `/live`, `/live/stream-by-id`).
* Resultado da atualização: **46 canais**, **46 URLs distintas** (0
  duplicadas), **46/46 tvg-logo oficiais confirmados**, **46/46 canais
  preservados**, **0 canais removidos**, **0 falhas temporárias**.
* **Nova checagem de cobertura** (adição ao resumo do script): todos os
  endereços oficiais descobertos na execução são comparados com a playlist
  final — `Cobertura da grade oficial: 17/17 endereços oficiais` (19 canais
  descobertos, 17 URLs distintas: os dois "Palavra Amiga (23h)" e a dupla
  Live FJU/True Podcast publicam o mesmo fluxo). Havendo endereço oficial
  fora da playlist, o script imprime `AVISO` na execução do GitHub Actions
  (diagnóstico apenas; nunca bloqueia a gravação).
* **Verificação independente** (`--verify-only`, nada gravado): **46** URLs
  testadas, **46 distintas** (0 duplicadas), **5** fluxos HLS ao vivo (Canal
  Jejum, TV Templo, TV Universal, Rede Aleluia e Unifé TV), **9** gravações
  encerradas ainda reproduzíveis, **32** fluxos fora do ar agora com
  manifesto oficial publicado, **0** falhas temporárias, **46/46** logos
  válidos.
* **Execução idempotente:** uma nova passagem do script gerou exatamente o
  mesmo arquivo (SHA-256 `b47ed4ab…` antes e depois), confirmando que
  nenhuma entrada é duplicada nem perdida entre execuções consecutivas.
* Títulos oficiais repetidos na playlist (**Encontro com Deus (9h30)** ×3,
  **Terapia do Amor (20h)** ×2, **Live FJU (16h)** ×2) correspondem a
  fluxos distintos (host, slug e logotipo diferentes), tal como aparecem no
  site — **46 URLs distintas** provam que não há duplicata. O único título
  da API ausente como rótulo é **True Podcast (20h)**, que publica o mesmo
  endereço da **Live FJU (16h)**: uma entrada por URL, com o nome do
  programa mais próximo do momento atual.

### Execução de 22/12/2026 (15h40–16h10 UTC) — varredura completa do site

* **Análise do site fora do script:** os menus de 23 países devolvem **36
  páginas** distintas — 7 de transmissão (`br-ao-vivo`, `us-lives`,
  `europe-live`, `africa-live`, `asia-live`, `live-events` e `en-vivo`) e 29
  auxiliares (Home, Catálogo, Filmes, Séries, Busca). A varredura das 36
  (`rows?limit=50&inside_limit=50`) achou **11 slugs com `hls_url`**, todos
  já conhecidos: nenhuma página escondia canal novo. A página argentina
  `en-vivo` e as páginas Home (`unife-tv`, presente nelas quando a página
  "Ao Vivo" não a lista) eram as únicas fontes ainda não lidas pelo script.
* **Endpoints reconfirmados** no bundle do site (`chunk-BINZ4RWE.js`):
  `streamingview/api/v1` → `/live/stream/list`, `/live/watch-stream`,
  `/live`, `/live/stream-by-id` e `/fast-channel/*` (estes respondem 404 —
  recurso desativado); `mediaview/api/v1` → `/pagebuilder/menu` e
  `/pagebuilder/pages/<id>/rows`. A página `br-ao-vivo` tem `pageId`
  `6ac2f10694f37355e8e5c860`.
* **Melhorias aplicadas ao script** (o mesmo arquivo, sem duplicatas):
  1. `is_live_page` passou a considerar também o **nome** da página, para
     incluir `en-vivo` ("En Vivo"), que não contém "live" no slug;
  2. leitura de **todas as páginas do site** (`fetch_site_pages`), com as
     páginas de transmissão primeiro — a ordem, o `on_page` e a completitude
     continuam definidos pela página BR;
  3. paginação **`inside_page`** das fileiras (antes uma fileira com mais de
     50 itens era truncada);
  4. erros da API com a **mensagem do corpo** (`HTTP 406 (This content is
     currently unavailable or private.)`);
  5. limite de corpo das respostas de 2 MB para **8 MB** (a Home do BR
     devolve ~1,4 MB por chamada).
* **Grade oficial na execução:** 10 canais descobertos — 5 contínuos (Canal
  Jejum, Rede Aleluia (Rádio), TV Templo, TV Universal e Unifé TV) + 5
  agendados (Corrente dos 70 (20h), Live FJU (16h), True Podcast (20h),
  Obreiros em foco (22h) e Palavra Amiga (23h)). `Cobertura da grade
  oficial: 9/9 endereços na playlist final` (o 10º comparte URL com outro
  programa). Entre uma execução e outra o CMS retirou da lista a **Palavra
  Amiga (12h)** e a **Fogo & Poder (11h)**, já exibidas: ambas continuam na
  playlist como gravações reproduzíveis — nada é removido por sair da grade.
* **Playlist final:** **46 canais**, **46 URLs distintas** (0 duplicadas),
  **46/46 tvg-logo** oficiais e válidos, **46/46 canais preservados** da
  playlist anterior (0 removidos).
* **Verificação independente** (`--verify-only`, nada gravado): 46 URLs
  testadas, **5** fluxos HLS ao vivo, **9** gravações ainda reproduzíveis,
  **32** fora do ar agora com manifesto oficial publicado, **0** falhas
  temporárias, **46/46** logos válidos.
* **Execução idempotente:** um `--dry-run` em seguida produziu exatamente o
  arquivo gravado (diff vazio), confirmando ausência de duplicatas e de
  perda de entradas entre execuções consecutivas.

### Execução de 23/12/2026 (05h UTC) — versão em espanhol do Estudo da Palavra

* **Canal novo identificado na grade oficial:** a fileira "Outros idiomas" da
  página `br-ao-vivo` publicou a versão em espanhol do **Estudo da Palavra
  de Deus (20h)** (`study-of-the-word-of-god-8-pm-1`, logotipo
  `.../22-12-2026/1797965080063-blob.jpg`,
  `https://index.akamaized.net/hls/live/2098925/tsespanho2312/master.m3u8`),
  ao lado das versões em português (`.../templo2312/master.m3u8`) e em
  inglês (`.../tsingles2312/master.m3u8`).
* **Correção na mesclagem:** as três versões têm o mesmo título oficial e
  usam o mesmo host; a versão em espanhol difere do slug português apenas
  pelo sufixo `-1`. A regra de republicação do CMS (`slug_base` + host)
  fundia as duas e descartava o fluxo em espanhol. Agora a união por sufixo
  numérico também exige **título e logotipo oficiais iguais** (ou logotipo
  ausente), preservando as versões em idiomas diferentes como entradas
  distintas.
* **Grade oficial na execução:** 21 canais descobertos — 5 contínuos (Canal
  Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV) + 16
  programas agendados. `Cobertura da grade oficial: 19/19 endereços
  oficiais na playlist final`.
* **Playlist final:** **48 canais**, **48 URLs distintas** (0 duplicadas),
  **48/48 tvg-logo** oficiais e válidos, **0 falhas temporárias**. A única
  entrada removida foi **Obreiros em foco (22h)** (`.../programas22122`),
  fora da grade oficial e com link HTTP 404 confirmado após nova
  verificação; as demais 47 entradas foram preservadas.
* **Verificação independente** (`--verify-only`): 48 URLs testadas,
  **6** fluxos HLS ao vivo (Canal Jejum, TV Templo, TV Universal, Rede
  Aleluia, Unifé TV e Fala Que Eu Te Escuto), **6** gravações ainda
  reproduzíveis, **36** fluxos fora do ar agora com manifesto oficial
  publicado, **0** falhas temporárias, **48/48** logos válidos.

### Execução de 23/12/2026 (05h20–05h45 UTC) — republicação diária do mesmo programa

* **Fontes reconfirmadas fora do script:** página `br-ao-vivo` (pageId
  `6ac2f10694f37355e8e5c860`) com **4 fileiras e 20 entradas** às 05h20
  (1 Reuniões + 8 Programas + 4 canais 24h + 7 "Outros idiomas"), **19
  entradas** alguns minutos depois, quando o CMS retirou a publicação de
  ontem; `/live` (`sessionList`) com **22 itens** (5 contínuos + 17
  agendados, incluindo a Unifé TV) e `/live/stream/list?type=1` com **4**.
* **Novo endereço oficial:** a página passou a publicar
  `speak-im-listening-1245-am-1` ("Fala Que Eu Te Escuto (0h45)",
  `.../programas2412/master.m3u8`) e a retirar `speak-im-listening-1245-am`
  (`.../programas2312/master.m3u8`) das listas — o CMS republica o mesmo
  programa para o dia seguinte com **logotipo novo**, e as duas publicações
  têm o mesmo título oficial, o mesmo host e slugs que só diferem pelo
  sufixo `-1`.
* **Bug corrigido na mesclagem:** a exigência de "mesmo logotipo" (que
  protege as versões em idiomas) fazia as duas publicações do mesmo
  programa virarem **duas entradas iguais** na playlist, e a regra que
  mantém distintos os vários endereços de um mesmo título+host impedia a
  absorção da entrada antiga. Agora a fusão também aceita os dois fluxos
  quando são o **mesmo caminho com a data trocada**
  (`same_dated_stream`: `.../programas2312` → `.../programas2412`), o que
  não se aplica a `templo2312` x `tsespanho2312` (idiomas) nem a
  `tsingles2012` x `tsespanhol2012` — essas seguem em entradas separadas.
  A entrada antiga é substituída pelo endereço publicado **hoje** na página
  "Ao Vivo", que é o que passará a ir ao ar no horário do programa.
* **Grade oficial na execução:** 20 canais descobertos — 5 contínuos (Canal
  Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV) + 15
  programas agendados. `Cobertura da grade oficial: 19/19 endereços
  oficiais na playlist final` (20 endereços distintos → 19 após a fusão das
  duas publicações de "Fala Que Eu Te Escuto (0h45)").
* **Playlist final:** **48 canais**, **48 URLs distintas** (0 duplicadas),
  **48/48 tvg-logo** oficiais e válidos, **48/48 canais da playlist
  anterior preservados** (nada foi removido por falha temporária: **0
  falhas temporárias**). A única mudança em relação ao início da execução
  foi o endereço de "Fala Que Eu Te Escuto (0h45)" (`programas2312` →
  `programas2412`), com a fusão da entrada duplicada.
* **Verificação independente** (`--verify-only`): 48 URLs testadas, **48
  distintas** (0 duplicadas), **5** fluxos HLS ao vivo (Canal Jejum, TV
  Templo, TV Universal, Rede Aleluia e Unifé TV), **6** gravações ainda
  reproduzíveis, **37** fluxos fora do ar agora com manifesto oficial
  publicado, **0** falhas temporárias, **48/48** logos válidos.
* **Execução idempotente:** uma nova passagem do script em seguida gerou
  exatamente o mesmo arquivo (diff vazio entre as duas gravações), com
  `Cobertura da grade oficial: 19/19` e `48/48 tvg-logo` — nenhuma entrada
  é duplicada nem perdida entre execuções consecutivas, que é o que
  acontece a cada 8 horas no GitHub Actions.

### Execução de 23/12/2026 (15h35–15h55 UTC) — conferência independente da completude

* **Varredura fora do script:** os menus de `country=BR, PT, MX, US, CA,
  AU, GB, ES, FR, IT, DE, NL, AR, AO, MZ, CV, NG, ZA, IN, PH, JP, CN, TL`
  continuam devolvendo **36 páginas**, das quais **7** são de transmissão
  (`br-ao-vivo`, `us-lives`, `live-events`, `europe-live`, `en-vivo`,
  `africa-live`, `asia-live`). Lendo **todas as 36 páginas** (e não só as
  de transmissão) aparecem **16 endereços HLS distintos** — todas as páginas
  regionais e auxiliares reutilizam os mesmos 16 fluxos — e **16/16 já
  estavam na playlist**: nenhuma URL do site ficou de fora.
* **Listas da API conferidas à parte:** `/live/stream/list` (10 `slug`s),
  `/live/stream/list?type=1` (contínuos) e `/live` (`sessionList`, 18
  `slug`s) → **0 URLs da API ausentes na playlist**; os 18 `slug`s foram
  consultados um a um em `watch-stream/<slug>` e os que hoje não publicam
  HLS (ex.: `fire-power-11-am`, HTTP 406) usam o endereço oficial já
  registrado (`[REUSO]`), nunca um endereço novo.
* **Grade oficial na execução:** 18 canais/programas descobertos (5
  contínuos + 13 agendados) → 17 endereços distintos (os dois horários de
  "Palavra Amiga" publicam o mesmo fluxo). `Cobertura da grade oficial:
  17/17 endereços oficiais na playlist final`.
* **Playlist final:** **48 canais**, **48 URLs distintas** (0 duplicadas),
  **48/48 tvg-logo** oficiais do `prod-cdn.univervideo.com` confirmados como
  imagem, **48/48 canais da playlist anterior preservados** (0 removidos, 0
  duplicados, 0 falhas temporárias). Títulos repetidos com URL e logotipo
  diferentes ("Estudo da Palavra de Deus (20h)" ×3, "Encontro com Deus
  (9h30)" ×3, "Live FJU (16h)" ×2, "Terapia do Amor (20h)" ×2) são fluxos
  oficiais distintos (idioma/região), não duplicatas.
* **Verificação independente** (`--verify-only`, nada gravado): 48 URLs
  testadas, **7** fluxos HLS ao vivo, **7** gravações ainda reproduzíveis,
  **34** fora do ar agora (programa fora do horário, manifesto publicado),
  **0** falhas temporárias, **48/48** logos válidos.
* **Execução idempotente:** a segunda passagem do script em seguida gerou
  exatamente o mesmo arquivo (diff vazio); a única alteração da primeira
  passagem foi a reordenação de `Fogo & Poder (11h)` conforme a ordem da
  página "Ao Vivo".
* **Teste de checkout limpo** (diretório temporário, sem `Univervideo.m3u`):
  o script recriou a playlist com **16 canais oficiais**, `Cobertura da
  grade oficial: 16/16`, **16/16 tvg-logo** válidos e nenhuma URL inventada
  — o endereço de `Fogo & Poder (11h)` só existe na playlist existente
  (hoje ele retorna HTTP 406 na API), por isso não aparece nesse cenário.
  No repositório, onde a playlist anterior está presente, ele é preservado
  pelo reuso do endereço oficial.

### Execução de 23/12/2026 (após correção do diagnóstico de cobertura)

* **Diagnóstico de cobertura corrigido:** o CMS publicou o mesmo
  **Palavra Amiga (23h)** em duas variantes de slug
  (`a-friendly-word-11-pm`, fluxo antigo `programas23122`, já gravado, e
  `a-friendly-word-11-pm-1`, fluxo atual `programas24122`). A mesclagem une
  as duas publicações numa única entrada com o endereço atual, mas o
  diagnóstico comparava apenas a URL final e acusava `18/19` endereços
  oficiais. Agora a entrada mesclada guarda as URLs oficiais absorvidas
  (`Channel.aliases`) e a cobertura fica correta (`19/19`), sem duplicar o
  canal na playlist.
* **Grade oficial na execução:** 19 canais descobertos (5 contínuos + 14
  programas agendados), `Cobertura da grade oficial: 19/19`.
* **Playlist final:** **49 canais**, **49 URLs distintas** (0 duplicadas),
  **49/49 tvg-logo** oficiais e válidos, **49/49 canais preservados** da
  playlist anterior, **0 falhas temporárias**.
* **Verificação independente** (`--verify-only`, nada gravado): 49 URLs
  testadas, **5** fluxos HLS ao vivo, **4** gravações ainda reproduzíveis,
  **40** fluxos fora do ar agora com manifesto oficial publicado, **0**
  falhas temporárias e **49/49** logos válidos.

### Execução de 23/12/2026 (21h05–21h40 UTC) — fim do endereço antigo do Live FJU

* **Fontes reconfirmadas fora do script:** menus de 23 países → **36
  páginas**; página `br-ao-vivo` (`pageId=6ac2f10694f37355e8e5c860`) com
  **4 fileiras e 18 entradas** (2 Reuniões + 7 Programas + 4 canais 24h +
  5 "Outros idiomas"); `/live/stream/list?type=1` com **4 itens**; `/live`
  (`sessionList`) com **20 itens** (5 contínuos + 15 agendados). Varredura
  das **36 páginas** (com paginação `inside_page`): **16 endereços HLS
  distintos**, todos já conhecidos — nenhum canal novo no site.
* **Canal duplicado encontrado e absorvido:** a playlist trazia **Live FJU
  (16h) ×2** — o endereço oficial atual
  (`bramd.akamaized.net/hls/live/20005656/podcast/playlist.m3u8`, publicado
  em todas as páginas do site) e um endereço antigo
  (`index.akamaized.net/hls/live/2098925/podcast/playlist.m3u8`) que nenhuma
  fonte oficial publica mais e cujo master não é atualizado desde
  **09/12/2026 18h51** (14 dias), com as variantes em 404
  (`Not found in all storage`). Era o mesmo canal em dois endereços, não
  dois canais.
* **Nova etapa no script** (mesmo arquivo, sem duplicatas): *endereço
  oficial antigo do mesmo canal*. Ela só remove uma entrada quando
  **todas** as condições valem — descoberta oficial completa, endereço não
  publicado por nenhuma fonte da execução, exatamente **uma** outra entrada
  da playlist com o mesmo título oficial já com o endereço oficial atual,
  nada reproduzindo agora (não é falha temporária) e master ainda publicado
  mas **sem atualização há 7 dias ou mais** (`Last-Modified`, campo novo em
  `ValidationResult`). O canal nunca sai: ele continua na playlist com o
  endereço do site. Sem essas condições nada é removido.
* **Grade oficial na execução:** 19 canais descobertos (5 contínuos + 14
  agendados), `Cobertura da grade oficial: 19/19`.
* **Playlist final:** **48 canais**, **48 URLs distintas** (0 duplicadas),
  **48/48 tvg-logo** oficiais e válidos, **49/49 canais da playlist
  anterior preservados** (nenhum canal perdido: o único registro absorvido
  era o endereço antigo do Live FJU), **0 falhas temporárias**. Títulos
  repetidos restantes são fluxos oficiais distintos (idioma/região):
  "Estudo da Palavra de Deus (20h)" ×3, "Terapia do Amor (18h)" ×3,
  "Encontro com Deus (9h30)" ×3.
* **Verificação independente** (`--verify-only`, nada gravado): 48 URLs
  testadas, **48 distintas** (0 duplicadas), **5** fluxos HLS ao vivo
  (Canal Jejum, TV Templo, TV Universal, Rede Aleluia e Unifé TV), **4**
  gravações ainda reproduzíveis, **39** fluxos fora do ar agora com
  manifesto oficial publicado, **0** falhas temporárias, **48/48** logos
  válidos.
* **Execução idempotente:** a segunda passagem em seguida gerou exatamente
  o mesmo arquivo (SHA-256 `db412f79…` antes e depois), com
  `Cobertura da grade oficial: 19/19`, **48/48 tvg-logo** e **0**
  `[SUBSTITUIDO]` — o endereço antigo já não existe mais para ser absorvido.

### Execução de 26/12/2026 (04h35 UTC)

* **Fontes oficiais conferidas:** página `br-ao-vivo` (page builder), as
  demais páginas regionais/auxiliares e as listas `/live/stream/list`,
  `/live/stream/list?type=1` e `/live` (`sessionList`) devolveram **13
  canais/programas oficiais** — 5 canais 24h (Canal Jejum, TV Templo, TV
  Universal, Rede Aleluia (Rádio) e Unifé TV) + 8 programas (os 7 agendados
  do dia e "Fala Que Eu Te Escuto (0h45)", no ar). `Cobertura da grade
  oficial: 13/13 endereços oficiais na playlist final`.
* **Playlist final:** **51 canais**, **51 URLs distintas** (0 duplicadas),
  **51/51 tvg-logo** oficiais e válidos, **51 dos 52** canais da playlist
  anterior preservados. A única entrada removida foi **Palavra Amiga (12h)**
  (`.../programas25122/master.m3u8`): fora da grade oficial e com HTTP 404
  confirmado em nova verificação após pausa (não é falha temporária).
* **Verificação independente** (`--verify-only`, nada gravado): 51 URLs
  testadas, 51 distintas, **6** fluxos HLS ao vivo (Canal Jejum, TV Templo,
  TV Universal, Rede Aleluia, Unifé TV e Fala Que Eu Te Escuto), **6**
  gravações ainda reproduzíveis, **37** fluxos fora do ar agora com manifesto
  oficial publicado, **2** falhas temporárias de rede (TLS) em URLs antigas
  de "Meditação da Palavra" — preservadas, e **51/51** logos válidos.

### Execução de 26/12/2026 (04h40–05h10 UTC) — verificação independente e duas melhorias

* **Descoberta reconferida fora do script** (mesmos endpoints, código
  próprio de conferência): `pagebuilder/menu` de 23 países → **36 páginas**
  (7 de transmissão + 29 auxiliares), fileiras paginadas em duas dimensões
  → **213 itens**; `/live/stream/list?type=1` → **5**, `/live/stream/list`
  → **7** e `/live` (`sessionList`) → **13**; `watch-stream` nos 13 slugs:
  5 devolvem `hls_url` (canais 24h) e 8 respondem `406`/`hls_url: null`
  (fora do horário), com o endereço publicado nas fileiras da página
  "Ao Vivo". Resultado: **13 fontes oficiais com HLS publicado**, **13/13
  já na playlist** (a única divergência aparente é o espaço duplo do título
  oficial "IntelliMen - Espanhol  (18h)", normalizado pelo script).
* **Arquivos JavaScript do site:** `main-45A2SNDL.js` + **93** chunks
  baixados e varridos: `streamingviewBaseUrl: ${apiUrl}/streamingview/api/v1`
  e `endpoints.live.{sessionList,stream,streamList,watchStream,streamById,requestRelease}`
  em `chunk-BINZ4RWE.js`; `endpoints.pagebuilder.{menu,pageRows}` em
  `chunk-NC54GC3N.js`. `fast-channel/list` existe no bundle, mas responde
  **HTTP 404** na API — não há canais rápidos a incluir. Nenhum endpoint
  novo com transmissão.
* **Playlist conferida:** **51 entradas**, **51 URLs distintas** (0
  duplicadas), **51/51 tvg-logo** apontando para a CDN oficial
  `prod-cdn.univervideo.com` e respondendo como imagem. Os 3 títulos
  repetidos ("Terapia do Amor (18h)", "Estudo da Palavra de Deus (20h)" e
  "Encontro com Deus (9h30)", 3 entradas cada) são fluxos oficiais
  distintos por idioma/região — hosts e caminhos diferentes, não duplicatas.
* **Links testados por verificação independente:** **44** responderam com
  `#EXTM3U` — **5 ao vivo agora** (Canal Jejum, TV Templo, TV Universal,
  Rede Aleluia e Fala Que Eu Te Escuto, que saiu do ar entre uma passagem e
  outra e passou a contar como gravação), **6 gravações** reprodutíveis e
  **33 masters publicados** com variantes fora do ar (programa fora do
  horário, manifesto continua no CDN); **7** com HTTP 404 são os programas
  de hoje, cujo endereço o site ainda não publicou — URLs oficiais
  mantidas. **51/51 logos** válidos.
* **Duas melhorias no próprio `update_univervideo.py`** (sem criar scripts
  duplicados, regra de analisar e melhorar o existente):
  **(1)** `confirm_site_api()` — a cada execução lê a página inicial
  (`window.__APP_CONFIG__` → `apiUrl`), o bundle principal e os chunks
  referenciados (limite `SITE_BUNDLE_SCAN_LIMIT = 60`) procurando
  `streamingview/api/v1` e `pagebuilder`, registrando no log
  `Site conferido: apiUrl=https://prodapi.univervideo.com; rotas
  streamingview/api/v1, pagebuilder localizadas no bundle (41 arquivo(s) JS
  lido(s))`. Diagnóstico: qualquer falha vira apenas aviso;
  **(2)** `UNAVAILABLE_STATUS = {400, 401, 403, 405, 451}` — o manifest
  respondendo "conteúdo indisponível no momento" (ex.: `{"error":"Content
  is unavailable"}` do Dacast na Unifé TV, restrição geográfica ou
  autenticação) passa a contar como transitório + fora do ar e **nunca**
  como link morto, ficando fora da lista de candidatos à poda. HTTP 404/410
  continua sendo "fluxo ainda não publicado" (definitivo), que é o que
  permite remover entradas antigas realmente abandonadas.
* **Execução real idempotente:** com as melhorias o script gravou a
  playlist e o SHA-256 não mudou (`e306117c5f04ebbf…` antes e depois):
  **51 canais**, cobertura **13/13**, **51/51** logos, **51/51 preservados**,
  **0** `[REMOVER]` e **0** `[SUBSTITUIDO]`.

### Execução de 26/12/2026 (15h UTC) — rota nova da página "Ao Vivo" e mais duas fontes da página Live

* **Site reestruturado:** `https://www.univervideo.com/pt/br-ao-vivo` (o
  endereço documentado no prompt) passou a responder **HTTP 404**; as rotas
  do bundle Angular são `live` (componente `LiveComponent`) e
  `live-streams/:type`, ou seja a página está em
  **`https://www.univervideo.com/pt/live`** (200, título "Ao Vivo | Univer
  Vídeo") e também responde em `/live`. O `page builder` continua
  publicando a página com `slug: br-ao-vivo` (`pageId
  6ac2f10694f37355e8e5c860`) nos menus de todos os países, então as fileiras
  e a completitude da descoberta não mudam. O HTML da página nova não
  contém nenhum `.m3u8` (dados vêm do bundle), por isso a descoberta segue
  pelos endpoints oficiais.
* **Arquivos JavaScript:** os 11 JS referenciados no HTML + 152 chunks
  alcançados por imports (**163 arquivos**, mais do que os 93 da execução
  das 04h40) foram baixados e varridos. Confirmado em
  `chunk-QJNHDOFU.js`: `endpoints.live = {sessionList:"/live",
  session:"/live", stream:"/live/stream", streamList:"/live/stream/list",
  watchStream:"/live/watch-stream", streamById:"/live/stream-by-id",
  notify, requestRelease, pageview, timezones:"/live/common/gettimezones"}`,
  com `streamingviewBaseUrl: ${apiUrl}/streamingview/api/v1`.
  `fast-channel/{list,details,epg-programs,...}` continua respondendo
  **HTTP 404** na API (não há "fast channels" a incluir).
* **`stream-by-id` não substitui `watch-stream`:** consultado com os `_id` da
  lista `/live`, responde 200 mas devolve apenas `_id`, `slug`,
  `is_published`, `is_public` e `status` — **sem `hls_url`** (o endereço só
  existe em `watch-stream/<slug>` e nas fileiras).
* **Chamadas da página Live do site:** o `LiveComponent` faz
  `listSessions(1, limit)` + `listStreams(type, 1, limit)` para `type=1`,
  `2` e `3`. Conferido fora do script: `type=1` → **4** itens (canais 24h),
  sem `type` e `type=2` → os mesmos **7** programas agendados, `type=3`
  ("recently broadcast") → **0**.
* **Descoberta reconferida fora do script:** menus de 72 códigos de país →
  as mesmas **36 páginas** (7 de transmissão + 29 auxiliares); fileiras
  paginadas nas duas dimensões de **todas** as 36 páginas → **12 slugs com
  `hls_url`** (grade BR/PT: Reuniões 1 + Programas 4 + Canais 24h 4 no BR
  e 5 com `country=PT` [acrescenta a Unifé TV] + Outros idiomas 2) — todos
  já na playlist; `/live` (`sessionList`) → **15 itens** (5 contínuos +
  10 agendados, 3 deles com `publish_status: 4`); `watch-stream` nos 15:
  5 devolvem `hls_url` e 3 respondem HTTP 406 (fora do horário), com o
  endereço publicado nas fileiras ou reaproveitado da playlist (`[REUSO]`).
  União das fontes: **15 oficiais**, nenhum endereço fora da playlist.
* **Grade de hoje:** 4 fileiras (Reuniões 1, Programas 4, Canais 24h 4/5,
  Outros idiomas 2) — mais enxuta do que as 4 fileiras e 25 entradas de
  20/12, porque os "Encontro com Deus" por país sairam da página.
* **Duas melhorias no `update_univervideo.py`** (sem criar scripts novos):
  **(1)** `check_live_routes()` — testa a cada execução as três rotas da
  página "Ao Vivo" (`/pt/br-ao-vivo`, `/pt/live`, `/live`) e avisa quando a
  documentada deixa de responder: hoje o log traz
  `AVISO: a página Ao Vivo do site mudou de rota (/pt/br-ao-vivo responde
  HTTP 404); rota atual: /pt/live, /live`; **(2)** a descoberta passou a
  consultar `type=2` e `type=3` de `/live/stream/list`, exatamente como o
  site faz — de `type=3` só entra item que o CMS publica com `hls_url`
  (transmissão encerrada que continua assistível), e as duas consultas não
  entram na cobertura oficial: se falharem, nada é removido por causa
  delas.
* **Execução real (com validação):** **2min18s**, dentro do horário do
  workflow. Resultado: **51 canais**, **51 URLs distintas** (0 duplicadas),
  **51/51 tvg-logo** oficiais e válidos, **51/51 preservados** da playlist
  anterior, cobertura da grade oficial **15/15**, **0** `[REMOVER]` e **0**
  `[SUBSTITUIDO]`; 33 entradas fora da grade foram reconfirmadas após
  pausa e todas mantidas porque o manifesto HLS continua publicado. Em
  relação ao commit anterior só mudaram 2 URLs com data no caminho:
  `programas20121` → `programas27121` (**Entrelinhas (20h)**) e
  `programas2612` → `programas2712` (**Fala Que Eu Te Escuto (0h45)**) — a
  lista de nomes ficou idêntica, nenhum canal saiu.
* **Verificação final** (`--verify-only`, nada gravado): **51 URLs**
  testadas, **51 distintas** (0 duplicadas), **6** fluxos HLS ao vivo, **6**
  gravações ainda reproduzíveis, **39** com manifesto publicado mas fora do
  ar agora (programa fora do horário), **0** falhas temporárias e **51/51**
  logos válidos. SHA-256 da playlist:
  `aebb73d7d5d128ebb5a7eb626b0f5710f64a7ccda19388962ad355a6cfd4a047`.

### Execução de 27/12/2026 (15h UTC)

* **Descoberta oficial:** página `br-ao-vivo` (page builder), demais páginas
  regionais/auxiliares e listas `/live/stream/list` (com e sem `type`),
  `type=2/3` e `/live` (`sessionList`) devolveram **23 canais/programas
  oficiais** — 5 contínuos (Canal Jejum, TV Templo, TV Universal, Rede
  Aleluia (Rádio) e Unifé TV) e 18 agendados — em **22 endereços HLS
  distintos**. `Cobertura da grade oficial: 22/22 endereços oficiais na
  playlist final` (dois programas argentinos dividem o mesmo fluxo).
* **Rota do site:** `https://www.univervideo.com/pt/br-ao-vivo` segue
  respondendo **HTTP 404**; a página "Ao Vivo" responde em `/pt/live` e
  `/live` (HTTP 200), e os endpoints foram reconfirmados nos arquivos JS do
  bundle (`streamingview/api/v1`, `pagebuilder` — 41 arquivos lidos).
* **Playlist final:** **53 canais**, **53 URLs distintas** (0 duplicadas),
  **53/53 tvg-logo** oficiais e válidos, **53/53 canais da playlist anterior
  preservados** (nenhuma URL removida ou adicionada; apenas a entrada do
  fluxo argentino passou a exibir o título oficial do programa mais próximo
  do horário atual, "Encuentro de hombres - Argentina (13h)", no lugar de
  "Encontro com Deus - Argentina (9h30)", mantendo o mesmo endereço).
* **Mudanças no arquivo:** apenas reordenação das entradas de programas
  conforme a ordem atual da página "Ao Vivo" e o título do fluxo argentino;
  nenhuma URL foi alterada. **0** `[REMOVER]`, **0** `[SUBSTITUIDO]`, **0**
  falhas temporárias. As 22 entradas fora da grade oficial seguem
  preservadas porque o manifesto HLS continua publicado.
* **Verificação independente** (`--verify-only`, nada gravado): **53 URLs**
  testadas, **53 distintas** (0 duplicadas), **6** fluxos HLS ao vivo,
  **13** gravações ainda reproduzíveis, **34** fluxos fora do ar agora com
  manifesto/URL oficial publicada, **0** falhas temporárias e **53/53**
  logos válidos. SHA-256 da playlist:
  `637597a6fe4af0184a09e2362baa3d162821051c98b4bd4142e295ce7e2b79e3`.

### Execução de 27/12/2026 (passagem subsequente) — reconferência e idempotência

* **Análise independente das fontes (fora do script):** página
  `br-ao-vivo` (pageId `6ac2f10694f37355e8e5c860`, `country=BR`) com **4
  fileiras e 13 itens** (Reuniões 3 + Programas 2 + Canais 24h 4 + Outros
  idiomas 4); `/live/stream/list?type=1` com **5 itens** (4 canais
  contínuos + "Encontro com Deus - Houston (9h)", que está no ar);
  `/live` (`sessionList`) com **23 itens** (5 contínuos + 18 agendados).
  Os dois slugs argentinos (`mens-meeting-argentina-1-pm` e
  `encounter-with-god-argentina-930`) publicam o **mesmo** fluxo
  (`argentina.akamaized.net/.../argentina/playlist.m3u8`) — a playlist
  mantém **uma** entrada, sem duplicata. Rota do site confirmada:
  `/pt/br-ao-vivo` = **HTTP 404**, `/pt/live` e `/live` = **HTTP 200**.
* **Fluxos de referência testados:** o endereço documentado da **TV
  Templo** (`644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/
  playlist.m3u8`), a **Canal Jejum** (`index.akamaized.net/.../
  canaldojejum/playlist.m3u8`) e a **Rede Aleluia**
  (`cdn-redealeluia.azrmcsoftbroadcast.com.br/live/redealeluia.m3u8`)
  responderam **HTTP 200** começando com `#EXTM3U` — a API continua
  publicando HLS real nos CDNs (Azion, Akamai e próprio da rádio).
* **Execução do script (EXIT 0):** `confirm_site_api()` reconfirmou
  `apiUrl=https://prodapi.univervideo.com` e as rotas
  `streamingview/api/v1` + `pagebuilder` em **41 arquivos JS** do bundle;
  `check_live_routes()` registrou a mudança de rota documentada. Descoberta
  oficial: **22 canais/programas** (5 contínuos + 17 agendados) em **22
  endereços HLS distintos**, `Cobertura da grade oficial: 22/22`. Um slug
  (`encounter-with-god-argentina-930`) foi descartado por não publicar
  `hls_url` em nenhuma fonte — o fluxo argentino segue na playlist pelo
  outro slug oficial. Os programas com `watch-stream` em HTTP 406
  ("conteúdo indisponível no momento") reaproveitaram o endereço oficial
  registrado (`[REUSO]`); os que ainda não publicaram o manifesto (HTTP
  404) entraram/mantiveram como `[AGENDADO]`.
* **Resultado:** **53 canais**, **53 URLs distintas** (0 duplicadas),
  **53/53 tvg-logo** oficiais e válidos, **53/53 canais da playlist
  anterior preservados** (0 removidos, 0 `[REMOVER]`, 0 `[SUBSTITUIDO]`,
  **0 falhas temporárias**). SHA-256 idêntico ao da execução das 15h —
  `637597a6fe4af0184a09e2362baa3d162821051c98b4bd4142e295ce7e2b79e3`
  —, ou seja a passagem subsequente foi **idempotente**: nenhuma entrada
  nova, nenhuma perdida, nenhuma duplicada.
* **Verificação independente** (`--verify-only`, nada gravado): **53 URLs**
  testadas, **53 distintas** (0 duplicadas), **6** fluxos HLS ao vivo,
  **13** gravações ainda reproduzíveis, **34** fluxos fora do ar agora com
  manifesto publicado, **0** falhas temporárias e **53/53** logos
  válidos. Estrutura conferida à parte (cabeçalho `#EXTM3U`, par
  `#EXTINF`↔URL, sem URL repetida): **válida**, pronta para o validador do
  workflow. Análise do `update_univervideo.py` concluída sem alterações de
  código: as 22 regras obrigatórias já estão implementadas (nunca grava
  playlist vazia, preservação por falha temporária, deduplicação por URL,
  `tvg-logo` oficial verificado, escrita atômica e checagem estrutural
  antes de gravar) — criar um segundo script seria duplicata, proibida
  pela regra 20.

### Execução de 27/12/2026 (após 21h UTC) — reanálise independente das fontes

* **Análise fora do script (feita com chamadas diretas à API):**
  * `pagebuilder/menu?country=` de 36 páginas localizadas em 7 páginas de
    transmissão: `br-ao-vivo` (pageId `6ac2f10694f37355e8e5c860`,
    `country=BR`), `us-lives`, `live-events` (CA), `europe-live`,
    `en-vivo` (AR), `africa-live` e `asia-live` — os mesmos 7 slugs já
    conhecidos, **nenhum canal novo**.
  * `pagebuilder/pages/<id>/rows` de `br-ao-vivo`: **4 fileiras** (Meetings,
    Programs, Free 24/7 Live Channels, Other Languages) com **9 itens
    declarados** (`count`) e **7 hidratados** com `hls_url`. Nas demais
    páginas regionais os itens hidratados são sempre os mesmos slugs BR.
    A diferença entre `count`/`total` e `hydratedCount` é do **servidor**:
    os itens que ainda não valem "agora" não são devolvidos (em `asia-live`
    a fileira "Programas" declara `total: 30` e devolve 3). Nenhuma outra
    rota existe — o bundle só publica `pagebuilder/menu` e
    `pagebuilder/pages/<id>/rows` (e o endpoint de fileira única
    `pages/<id>/rows/<rowId>` devolve exatamente os mesmos itens
    hidratados), então o restante não é recuperável por nenhum endpoint
    público.
  * `/live/stream/list?type=1` → **4** (Canal Jejum, Rede Aleluia (Rádio),
    TV Templo, TV Universal); sem `type` e com `type=2` → **3** agendados
    (Vigília, Entrelinhas, FJU CAST); `type=3` → **0**.
  * `/live` (`sessionList`) → **10 itens**: 5 contínuos (+ Unifé TV) e 5
    agendados (`addiction-can-be-cured-3-pm`,
    `encounter-with-god-los-angeles-10-am`, `vigil-for-your-soul-6-pm`,
    `between-the-lines-8-pm`, `fju-cast-9-pm`).
  * `watch-stream/<slug>` consultado para **os 10 slugs**: HTTP 200 em 9,
    com `hls_url` publicado nos 5 contínuos; HTTP **406** ("conteúdo
    indisponível no momento") em `encounter-with-god-los-angeles-10-am`.
    O `new_thumbnail_images.default.to` de cada resposta é a origem dos
    `tvg-logo` (CDN `prod-cdn.univervideo.com`).
  * `fast-channel/list` → HTTP 404 (rota inexistente nesta API).
* **Execução do script (EXIT 0):** descoberta oficial de **10
  canais/programas** (5 contínuos 24h + 5 agendados) em **10 endereços
  oficiais**, `Cobertura da grade oficial: 10/10`; **53 canais** na playlist
  final, **53 URLs distintas** (0 duplicadas), **53/53 tvg-logo** oficiais e
  válidos, **53/53 canais da playlist anterior preservados** (0 `[REMOVER]`,
  0 `[SUBSTITUIDO]`, 0 falhas temporárias). A gravação foi **idempotente**:
  o arquivo final é byte a byte igual ao anterior.
* **Rota do site:** `/pt/br-ao-vivo` segue em **HTTP 404**; `/pt/live` e
  `/live` respondem 200. Os endpoints foram reconfirmados no bundle
  (`streamingview/api/v1`, `pagebuilder` — 41 arquivos JS lidos).
* **Verificação independente** (`--verify-only`, nada gravado): **53 URLs**
  testadas, **53 distintas** (0 duplicadas), **6** fluxos HLS ao vivo
  (TV Templo, TV Universal, Canal Jejum, Rede Aleluia (Rádio), Unifé TV e
  Vigília Pela Sua Alma (18h)), **15** gravações ainda reproduzíveis, **32**
  fluxos fora do ar agora com manifesto HLS publicado, **0** falhas
  temporárias e **53/53** logos válidos. Conferência estrutural com o
  mesmo validador do workflow: **válida** (53 pares `#EXTINF`↔URL, 53 URLs
  distintas, 48 títulos distintos — os repetidos são streams oficiais
  distintos em hosts/idiomas diferentes). SHA-256:
  `bd7ca11bf6662187ed2a7a2afe7c08003fc7814fe1ca784efe100b7b7cc97a20`.
* **Análise do `update_univervideo.py`:** sem alterações de código. As 22
  regras obrigatórias já estão implementadas (descoberta por 7 páginas
  "Ao Vivo" + 4 listas da API + `watch-stream`, preservação por falha
  temporária e por manifesto publicado, deduplicação por URL, `tvg-logo`
  oficial verificado, escrita atômica e checagem estrutural antes de
  gravar) e a passagem atual provou idempotência; um segundo script seria
  duplicata, proibida pela regra 20.

### Execução de 28/12/2026 — migração de CDN da Meditação da Palavra (Português)

* **Análise independente das fontes:** a página `br-ao-vivo` (page builder,
  `country=BR`) e `/live/stream/list` publicam **Meditação da Palavra (8h) -
  Português** (`meditation-on-the-word-8-am-portuguese`) com o novo endereço
  `https://meditacao.akamaized.net/hls/live/20007904/meditacao/playlist.m3u8`
  (master atualizado em 28/12/2026 e variantes 720p/480p/360p/240p
  publicadas). O endereço antigo
  `https://index.akamaized.net/hls/live/2098925/meditacao/playlist.m3u8`
  continua publicando apenas o master (variantes em 404, `Last-Modified` de
  25/12/2026) e não é mais publicado por nenhuma fonte oficial.
* **Melhoria no script (mesmo `update_univervideo.py`, sem duplicatas):**
  novo helper `stream_path_signature()` + regra na mesclagem — quando uma
  entrada preservada (sem slug) e um canal oficial descoberto agora têm o
  **mesmo título** e o **mesmo caminho de fluxo** ignorando host e número do
  live (`/hls/live/<id>/...`), trata-se do mesmo canal migrado de CDN; a
  entrada antiga é absorvida e substituída pelo endereço oficial atual, sem
  duplicar o canal. Canais distintos com o mesmo título em hosts/idiomas
  diferentes (ex.: **Terapia do Amor**, **Estudo da Palavra de Deus**,
  **Encontro com Deus**) continuam separados porque seus caminhos de fluxo
  são diferentes.
* **Execução do script (EXIT 0):** descoberta oficial de **22 canais**
  (5 contínuos + 17 programas agendados), **21/21** endereços oficiais
  cobertos na playlist final; **55 canais**, **55 URLs distintas** (0
  duplicadas), **55/55 tvg-logo** oficiais e válidos, **0 canais removidos**
  por falha temporária (55 preservados; a única mudança de endereço foi a
  migração acima, na mesma entrada).
* **Verificação dos links:** os 5 canais 24h responderam HLS ao vivo (Canal
  Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV); 12
  gravações encerradas seguem reproduzíveis; 13 programas agendados fora do
  horário mantêm a URL oficial; 25 masters de programas/versões regionais
  seguem publicados com variantes em 404 e foram preservados.

### Execução de 28/12/2026 — verificação cruzada independente (site, bundle e links)

Nesta passagem o script **não precisou de alteração de código**: a análise
independente das fontes confirmou tudo o que ele já implementa. Os números
abairam de verificações feitas fora do próprio script, com consultas
separadas à API, ao page builder e aos arquivos do site.

* **Varredura de todas as páginas do site (regras 1 e 2):** os menus do page
  builder de 23 países devolvem **36 páginas**; a leitura de todas as
  fileiras (com paginação interna) encontrou **419 itens** únicos, dos quais
  apenas **17 têm endereço HLS publicado hoje** — e **os 17 já estão na
  playlist** (0 ausentes). Os demais 402 são filmes/séries (VOD, sem
  `hls_url`) e nunca podem entrar na playlist. As fileiras com
  `count>0, hydratedCount=0` (ex.: `Meetings` da Argentina e `United
  Kingdom` da Europa) estão vazias também para o próprio site, em qualquer
  `country`: não há canal a adicionar ali.
* **Mapa completo de endpoints no bundle (regras 3 e 5):** o objeto
  `endpoints` extraído dos 93 chunks do site confirma
  `live.sessionList=/live`, `live.streamList=/live/stream/list`,
  `live.watchStream=/live/watch-stream`, `live.streamById=/live/stream-by-id`,
  `pagebuilder.menu=/pagebuilder/menu`,
  `pagebuilder.pageRows=/pagebuilder/pages/<id>/rows`, além de
  `fastChannel.{list,details,epgPrograms,program-guide,...}=/fast-channel/*`
  — **todos respondem HTTP 404**, ou seja, não existe "fast channel" a
  incluir (nenhum endpoint restante de listagem foi encontrado). As
  varreduras de `type=1` (4 canais), `type=2` (12 agendados), `type=3`
  (0 itens) e `/live` (22 itens) batem com o que o script já consulta.
* **Cobertura e nomes (regras 8 e 11):** os **22 slugs** publicados em
  `/live` têm título oficial em português conferido um a um na playlist:
  **21/22 idênticos**; o único sem par direto é `fju-live-4-pm`
  (**Live FJU (16h)**, `publish_status=1`, sem `hls_url`), que divide o
  mesmo fluxo oficial de `fju-cast-9-pm` (**FJU CAST (21h)**,
  `publish_status=3`, `bramd.akamaized.net/.../podcast/playlist.m3u8`) —
  uma entrada por URL, com o nome do programa cuja exibição está mais
  próxima do momento atual. Os 3 títulos repetidos da playlist
  (**Encontro com Deus (9h30)** ×3, **Terapia do Amor (18h)** ×2,
  **Estudo da Palavra de Deus (20h)** ×3) são versões oficiais distintas
  (português/espanhol/inglês) em hosts e caminhos diferentes: 55 URLs
  distintas, 50 títulos distintos, **0 URLs duplicadas**.
* **Rota do site (regra 1):** reconfirmado que
  `https://www.univervideo.com/pt/br-ao-vivo` responde **HTTP 404** e a
  página de transmissões está em `/pt/live` e `/live` (HTTP 200); as
  fileiras continuam vindo do page builder pelo `pageId` `br-ao-vivo`, que
  segue ativo.
* **Verificação independente dos 55 links (regra 9):** todas as 55 URLs
  foram requisitadas fora do script — **48 devolvem `#EXTM3U` válido**
  agora (incluindo a Unifé TV, que exige seguir o redirecionamento do
  Dacast para `cdn-cloudfront.../master.m3u8`); as **7** restantes são os
  endereços oficiais de hoje ainda não publicados
  (`templo2812`, `templo28121`, `tvtemplouniver2812`,
  `tvtemplouniver28121`, `programas2812`, `programas28121`,
  `programas28122` → HTTP 404 `Egress retrieve ... not found`), que passam
  a responder na hora da exibição. Nenhum link é invenção: todos vêm do
  site.
* **Execução do script (EXIT 0, 103 s):** descoberta de **22 canais**
  (5 contínuos + 17 agendados), **21/21** endereços oficiais cobertos,
  **55 canais**, **55 URLs distintas**, **0 removidos**, **0 duplicados**,
  **55/55 tvg-logo** oficiais e válidos (amostra de 8 logotipos com HTTP
  200 `image/*` no CDN). Conteúdo idêntico ao da execução anterior:
  idempotência comprovada. SHA-256:
  `91510ccf510fd0097d30cdb5e21951e7030a717de8d1ad126b027407a0625c58`.
* **`--verify-only` (EXIT 0):** **5** links HLS ao vivo, **12**
  reproduzíveis como gravação encerrada, **38** fora do ar agora (13
  programas agendados + 25 masters com variantes em 404), **0 falhas
  temporárias**, **55/55 logos** válidos, **0 URLs duplicadas**.

### Execução de 29/12/2026 (05h55–06h05 UTC) — playlist com 56 canais

* **Fontes reconsultadas fora do script** (regras 1–6): a rota documentada
  `/pt/br-ao-vivo` segue em **HTTP 404** e a página de transmissões responde
  em `/pt/live` e `/live` (200) — `check_live_routes()` registrou o aviso;
  `watch-stream/tv-templo` devolveu `title: "TV Templo"`, `hls_url:
  https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
  (o mesmo endereço da playlist) e o logotipo oficial
  `new_thumbnail_images.default.to`, conferido no CDN com HTTP 200 e
  **308 KB de JPEG** (o CDN devolve `application/octet-stream`, por isso o
  validador também checa a assinatura binária); o master da TV Templo
  responde HTTP 200 `application/vnd.apple.mpegurl`. O bundle do site foi
  relido (**41 arquivos JS**), confirmando `streamingview/api/v1` e
  `pagebuilder`.
* **Estado anterior:** a última execução documentada (28/12) tinha gravado
  **55 canais**; a passagem da madrugada de 29/12 (commit `57a8621`, sem
  registro no README) levou a **56** — **Obreiros em foco (22h)**
  (`.../tvtemplouniver29122/master.m3u8`) voltou à grade oficial depois de
  ter saído em 23/12, o rótulo do fluxo `bramd.akamaized.net/.../podcast/`
  passou de **FJU CAST (21h)** para **Live FJU (16h)** (uma entrada por URL,
  com o programa mais próximo da hora) e os fluxos datados de **Corrente dos
  70 (10h/20h)**, **Morning Show (7h)**, **Inteligência e Fé (8h)**,
  **Fogo & Poder (11h)**, **Palavra Amiga (12h)** e **Fala Que Eu Te Escuto
  (0h45)** foram republicados para 29/12 e 30/12 na mesma entrada de cada
  canal.
* **Execução do script (EXIT 0):** descoberta de **20 canais** (5 contínuos
  + 15 programas agendados), `Cobertura da grade oficial: 17/17 endereços
  oficiais na playlist final`; **56 canais**, **56 URLs distintas** (0
  duplicadas), **56/56 tvg-logo** oficiais e válidos, **56/56 canais da
  playlist anterior preservados** (0 removidos, 0 falhas temporárias). 4
  canais reaproveitaram o endereço oficial já registrado (`[REUSO]`, com
  `watch-stream` em HTTP 406): **Live FJU (16h)**, **Palavra Amiga (23h)**,
  **Prosperidade com Deus (18h30)** e **Prosperidade com Deus (22h)** —
  nenhum endereço novo foi gerado.
* **Verificação dos links na própria execução:** **5** fluxos HLS ao vivo
  (Canal Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV),
  **11** gravações encerradas ainda reproduzíveis, **9** programas
  agendados fora do horário com a URL oficial mantida e **31** masters
  publicados com variantes em 404 (preservados). Os 9 programas do dia
  (Corrente dos 70 10h/20h, Morning Show, Inteligência e Fé, Fogo & Poder,
  Palavra Amiga 12h, Live FJU, Obreiros em foco e Fala Que Eu Te Escuto)
  publicaram hoje os caminhos `...2912...`/`...3012...`, que respondem 404
  até a exibição — URLs oficiais mantidas, conforme a regra 16.
* **`--verify-only` (EXIT 0, nada gravado):** **56** URLs testadas, **56
  distintas** (0 duplicadas), **5** fluxos HLS ao vivo, **11** gravações
  reproduzíveis, **40** fora do ar agora com manifesto oficial publicado,
  **0 falhas temporárias**, **56/56 logos** válidos.
* **Validação estrutural** (o mesmo script do workflow `uni.yml`): **56
  pares `#EXTINF`↔URL**, cabeçalho `#EXTM3U`, sem BOM e com finais de linha
  LF — **playlist estruturalmente válida**.
* **Idempotência:** três execuções consecutivas geraram exatamente o mesmo
  arquivo (SHA-256 `c9e589f2b35a8778e847ccc7805e12f9ba93a06ab55fb25e848862667d1c1c70`
  antes e depois). A única diferença em relação ao commit anterior é a
  reordenação de **Palavra Amiga (23h)** e **Prosperidade com Deus (22h)**
  para a ordem exibida hoje na página "Ao Vivo": nenhum canal foi
  adicionado, removido ou duplicado por esta execução.
* **Análise do `update_univervideo.py` (regra 20):** sem alteração de
  código — as 22 regras obrigatórias já estão implementadas (descoberta por
  7 páginas "Ao Vivo" + 4 listas da API + `watch-stream`, preservação por
  falha temporária e por manifesto publicado, deduplicação por URL,
  `tvg-logo` oficial verificado, escrita atômica e checagem estrutural
  antes de gravar) e a passagem atual provou a idempotência; criar um segundo
  script seria duplicata desnecessária, proibida pela mesma regra. Os
  workflows em `.github/workflows/` não foram tocados.

### Execução de 29/12/2026 (16h15 UTC) — verificação e nova ordenação

* **Fontes reconsultadas:** `watch-stream/tv-templo` confirmou `title: "TV Templo"`, `hls_url` Azion e logotipo oficial; a rota documentada `/pt/br-ao-vivo` segue em HTTP 404 e `/pt/live` / `/live` respondem 200 (o script registra o aviso e lê as fileiras pelo page builder). O bundle do site foi reconferido (41 arquivos JS) com `streamingview/api/v1` e `pagebuilder`.
* **Grade oficial:** 12 canais/programas descobertos (5 contínuos 24h + 7 agendados), `Cobertura da grade oficial: 10/10 endereços oficiais na playlist final` (os outros dois itens — `True Podcast (20h)` e `FJU CAST (21h)` — compartilham o fluxo oficial já presente de `Live FJU (16h)`).
* **Execução do script (EXIT 0):** **56 canais**, **56 URLs distintas** (0 duplicadas), **56/56 tvg-logo** oficiais e válidos, **56/56 canais da playlist anterior preservados** (0 removidos, 0 falhas temporárias). A única mudança no arquivo foi a reordenação de 10 entradas para acompanhar a ordem exibida hoje na página "Ao Vivo"; nenhum canal foi adicionado, removido ou duplicado.
* **`--verify-only` (EXIT 0, nada gravado):** **56 URLs** testadas, **56 distintas** (0 duplicadas), **5** fluxos HLS ao vivo (TV Templo, TV Universal, Canal Jejum, Rede Aleluia (Rádio) e Unifé TV), **9** gravações encerradas ainda reproduzíveis, **42** fora do ar agora com manifesto oficial publicado, **0** falhas temporárias, **56/56** logos válidos.
* **Script (`update_univervideo.py`):** sem alteração de código — já cobre todas as regras obrigatórias, preservação, deduplicação e idempotência; os workflows em `.github/workflows/` não foram tocados.

### Execução de 29/12/2026 (16h20–16h25 UTC) — reconferência independente e idempotência

* **Fontes reconsultadas fora do script** (regras 1–6): `watch-stream/tv-templo` devolveu `title: "TV Templo"`, `hls_url` Azion (`644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`) e logotipo oficial; rotas do site: `/pt/br-ao-vivo` = **HTTP 404**, `/pt/live` e `/live` = **HTTP 200**; listas da API: `stream/list?type=1` → **4** (canais 24h), `stream/list` → **5** agendados e `/live` (`sessionList`) → **12 itens** (5 contínuos + 7 agendados); fileiras da página `br-ao-vivo` (pageId `6ac2f10694f37355e8e5c860`, `country=BR`) → **4 fileiras, 9 itens, 9 com `hls_url`** (Reuniões 1 + Programas 4 + Canais 24h 4; "Outros idiomas" vazia).
* **Arquivos JavaScript (regra 5):** `main-45A2SNDL.js` + 93 chunks baixados; `streamingviewBaseUrl: ${apiUrl}/streamingview/api/v1` com `live.{sessionList,streamList,watchStream,streamById}` em `chunk-BINZ4RWE.js` e `pagebuilder.pageRows` em `chunk-NC54GC3N.js` — os endpoints consultados continuam sendo os do próprio site.
* **Amostra de links testada diretamente (regra 9):** TV Templo e TV Universal (Azion), Canal Jejum e Live FJU (Akamai), Rede Aleluia e Unifé TV (Dacast, seguindo o redirecionamento 302 → CloudFront) — todos **HTTP 200** começando com `#EXTM3U` (`application/vnd.apple.mpegurl` / `application/x-mpegURL`).
* **Execução do script (EXIT 0):** descoberta de **12 canais** (5 contínuos + 7 agendados), `Cobertura da grade oficial: 10/10 endereços oficiais na playlist final`; **56 canais**, **56 URLs distintas** (0 duplicadas), **56/56 tvg-logo** oficiais e válidos, **56/56 canais da playlist anterior preservados** (0 removidos, 0 falhas temporárias). Gravação **idempotente**: SHA-256 `86672d8c831d8524f853c13688a424e031dd63a16c072ca9b9e0ad53c1d71613` antes e depois; as únicas diferenças em relação ao commit anterior são a reordenação de 10 entradas (ordem atual da página "Ao Vivo").
* **`--verify-only` (EXIT 0, nada gravado):** **56 URLs** testadas, **56 distintas** (0 duplicadas), **5** fluxos HLS ao vivo (Canal Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV), **9** gravações ainda reproduzíveis, **42** fora do ar agora com manifesto oficial publicado, **0 falhas temporárias**, **56/56 logos** válidos.
* **Validação estrutural** (o mesmo validador do workflow `uni.yml`): **56 pares `#EXTINF`↔URL**, cabeçalho `#EXTM3U`, **56/56 com `tvg-logo` https**, 0 URLs duplicadas — **playlist estruturalmente válida**.
* **Análise do `update_univervideo.py` (regra 20):** sem alteração de código — as 22 regras obrigatórias já estão implementadas e a passagem atual provou a idempotência; criar um segundo script seria duplicata desnecessária. Os workflows em `.github/workflows/` não foram tocados.

### Execução de 30/12/2026 (04h55–05h35 UTC) — 57 canais, duas melhorias e teste das regras de falha

* **Fontes reconsultadas fora do script (regras 1–6):**
  * **Rotas do site:** `https://www.univervideo.com/pt/br-ao-vivo` segue em
    **HTTP 404** (reestruturação do Angular); a página "Ao Vivo" responde em
    `/pt/live` e `/live` (**HTTP 200**). O `page builder` continua publicando
    o `slug: br-ao-vivo` (`pageId 6ac2f10694f37355e8e5c860`).
  * **Endpoint individual:** `watch-stream/tv-templo` devolveu
    `title: "TV Templo"`, `hls_url:
    https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
    (o mesmo da referência do prompt) e o logotipo oficial
    `new_thumbnail_images.default.to`, servido pelo CDN com **HTTP 200** e
    **308.533 bytes** de JPEG 1920×1080 (`file` confirma `JPEG image data`;
    o CDN devolve `application/octet-stream`, por isso o validador também
    checa a assinatura binária).
  * **Listas da API:** `stream/list?type=1` → **4–5** (varia com o que está
    no ar; incluiu "Fala Que Eu Te Escuto (0h45)" enquanto ela exibia),
    `stream/list` e `stream/list?type=2` → **12 agendados**,
    `stream/list?type=3` → **0**, `/live` (`sessionList`) → **17 itens**
    (5 contínuos + 12 agendados). Nenhum `hls_url` da API está fora da
    playlist.
  * **Varredura das 36 páginas do site (fora do script):** menus de 23
    países → **36 páginas** (7 de transmissão: `br-ao-vivo`, `us-lives`,
    `europe-live`, `africa-live`, `asia-live`, `live-events` e `en-vivo`);
    fileiras paginadas nas duas dimensões → **413 itens únicos**, dos quais
    **17 têm `hls_url` publicado — e os 17 já estão na playlist** (0
    ausentes). Os 396 restantes são VOD (filmes/séries) sem `hls_url`.
  * **`watch-stream` nos 17 slugs oficiais:** nenhum endereço HLS publicado
    pela API ficou fora da playlist (**0 ausentes**).
  * **Arquivos JavaScript (regra 5):** `main-45A2SNDL.js` + **60 chunks**
    baixados e varridos. Em `chunk-BINZ4RWE.js` continua o mapa completo de
    endpoints: `live.{sessionList:"/live", stream:"/live/stream",
    streamList:"/live/stream/list", watchStream:"/live/watch-stream",
    streamById:"/live/stream-by-id", ...}`, `pagebuilder.{menu,pageRows}`
    e `fastChannel.{list,details,epgPrograms,...}` — `fast-channel/list`
    segue respondendo **HTTP 404** (não há "fast channels" a incluir).
    Bases confirmadas no bundle: `` `${apiUrl}/streamingview/api/v1` `` e
    `` `${apiUrl}/mediaview/api/v1` ``, com `apiUrl:
    https://prodapi.univervideo.com`.
* **Estado anterior:** a última execução documentada (29/12) gravou **56
  canais**; o commit `3d76776` (30/12 00h18, GitHub Actions) levou a **57**
  com a inclusão de **Estudo da Palavra de Deus | Argentina (20h)**
  (`.../hls/live/2098925/argentina/playlist.m3u8`).
* **Execução do script (EXIT 0, ~2 min):** descoberta oficial de **19
  canais** (5 contínuos + 14 agendados), `Cobertura da grade oficial: 19/19
  endereços oficiais na playlist final`; **57 canais**, **57 URLs
  distintas** (0 duplicadas), **57/57 tvg-logo** oficiais e válidos,
  **57/57 canais da playlist anterior preservados** (0 removidos, 0
  `[REMOVER]`, 0 `[SUBSTITUIDO]`, **0 falhas temporárias**). Atualizações
  oficiais do dia refletidas na mesma entrada de cada canal: **Palavra Amiga
  (23h)** passou a `.../programas30123/master.m3u8` (a gravação de 29/12
  `programas29122` saiu) e **Fala Que Eu Te Escuto (0h45)** foi republicada
  para `.../programas3112/master.m3u8` (31/12); os logotipos oficiais de
  **Live FJU (16h)**, **Fala Que Eu Te Escuto (0h45)** e **Palavra Amiga
  (23h)** passaram para as imagens publicadas em 30-12-2026.
* **`--verify-only` (EXIT 0, nada gravado):** **57 URLs** testadas, **57
  distintas** (0 duplicadas), **5** fluxos HLS ao vivo (Canal Jejum, TV
  Templo, TV Universal, Rede Aleluia (Rádio) e Unifé TV), **5** gravações
  ainda reproduzíveis, **47** fora do ar agora — **39** com master HLS
  publicado e variantes em 404 (programa fora do horário) + **8** URLs
  oficiais de hoje/amanhã ainda não publicadas (`templo3012`,
  `tsespanhol3012`, `tvtemplouniver3012`, `tvtemplouniver30121`,
  `programas30121`, `programas30122`, `programas30123`, `programas3112`)
  —, **0 falhas temporárias**, **57/57 logos** válidos.
* **Amostra de links testada diretamente (regra 9):** TV Templo e TV
  Universal (Azion), Canal Jejum (Akamai), Rede Aleluia (CDN próprio) e
  Unifé TV (Dacast, seguindo o redirecionamento) — todos **HTTP 200**
  começando com `#EXTM3U`; as URLs dos programas do dia respondem **404**
  `{"error":...}` até a exibição (URL oficial mantida, regra 16).
* **Validação estrutural** (o mesmo validador do workflow `uni.yml`): **57
  pares `#EXTINF`↔URL**, cabeçalho `#EXTM3U`, **57/57 com `tvg-logo`
  https**, 57 URLs distintas — **playlist estruturalmente válida**. SHA-256:
  `5b585dceede111057d293e42c3a3f194866d5b60e862130c7e83b50c8572529b`.
* **Teste das regras 16/17 (fora do repositório, em diretório temporário):**
  **(1)** API e site apontando para domínios inexistentes → **EXIT 0** e
  SHA-256 **idêntico** ("Nenhum canal ao vivo confirmado. Playlist existente
  preservada."); **(2)** API no ar devolvendo **zero** canais → **EXIT 0** e
  SHA-256 **idêntico**; **(3)** playlist ausente + API inacessível →
  **EXIT 1** e **nenhum arquivo criado** (nunca uma M3U vazia). As três
  passaram.
* **Duas melhorias no próprio `update_univervideo.py`** (regra 20: melhorar
  o existente, sem criar scripts duplicados):
  **(1)** `SITE_API_MARKERS` passou a incluir **`mediaview/api/v1`** — o
  script usa duas bases de API (`streamingview` e `mediaview`) e só
  confirmava uma; agora uma troca da base do page builder aparece no log
  (`Site conferido: apiUrl=https://prodapi.univervideo.com; rotas
  streamingview/api/v1, mediaview/api/v1, pagebuilder localizadas no bundle
  (41 arquivo(s) JS lido(s))`), sem aumentar o número de arquivos lidos;
  **(2)** a checagem estrutural final passou a comparar as URLs **na forma
  normalizada** (esquema e host em minúsculas), para dois endereços que só
  diferissem em caixa não chegarem ao arquivo como "canais" diferentes.
  Nenhuma das duas alterações muda o conteúdo da playlist.
* **Workflows em `.github/workflows/` não foram tocados.**

### Execução de 30/12/2026 (15h45–15h55 UTC) — dois programas internacionais no mesmo fluxo

* **Fontes reconsultadas fora do script (regras 1–6):**
  * **Rotas do site:** `https://www.univervideo.com/pt/br-ao-vivo` segue em
    **HTTP 404**; `/pt/live` e `/live` respondem **HTTP 200**. O bundle do
    site foi reconferido pelo script (41 arquivos JS, bases
    `streamingview/api/v1`, `mediaview/api/v1` e `pagebuilder`).
  * **Endpoint individual:** `watch-stream/tv-templo` confirmou
    `title: "TV Templo"`, `hls_url`
    `https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
    e logotipo oficial no CDN.
  * **Listas da API:** `stream/list?type=1` → **6** (4 canais 24h + os
    programas no ar "Palavra Amiga (12h)" e "Escola da Fé Inteligente
    (17h30)"), `stream/list` / `type=2` → **11**, `type=3` → **0**, `/live`
    (`sessionList`) → **20 itens** (5 canais contínuos + 15 programas).
  * **Página `br-ao-vivo` (page builder, `country=BR` e `country=PT`):**
    **4 fileiras e 18 entradas** — Reuniões 1, Programas 4, Canais 24h 4 no BR
    (5 no PT, acrescentando **Unifé TV**) e **8 em "Outros idiomas"**.
* **Novos programas oficiais identificados:** **La Veillée de l’Honneur**
  (`the-vigil-of-honor`, francês) e **Night Vigil of Honour**
  (`night-vigil-of-honour`, inglês) entraram nas listas e na fileira "Outros
  idiomas". Eles compartilham o fluxo de programas já presentes:
  `franca-univerlive.akamaized.net/.../franca/playlist.m3u8` (também usado
  por "Escola da Fé (19h30)") e
  `africadosul.akamaized.net/.../africa/playlist.m3u8` (também usado por
  "Escola da Fé Inteligente (17h30)"). Pela regra de uma entrada por URL, o
  script manteve os títulos dos programas mais próximos do horário atual,
  sem duplicar fluxos nem inventar endereços.
* **Execução do script (EXIT 0):** descoberta de **20 canais/programas**
  (5 contínuos + 15 agendados), `Cobertura da grade oficial: 18/18
  endereços oficiais na playlist final` (os programas que dividem fluxo
  usam a mesma URL); **57 canais**, **57 URLs distintas** (0 duplicadas),
  **57/57 tvg-logo** oficiais e válidos, **57/57 canais da playlist anterior
  preservados** (0 removidos, 0 `[SUBSTITUIDO]`, 0 falhas temporárias).
  A única mudança no arquivo foi a reordenação de **Fogo & Poder (11h)**,
  **Morning Show (7h)** e **Inteligência e Fé com Renato Cardoso (8h)** para
  acompanhar a ordem exibida hoje na página "Ao Vivo".
* **`--verify-only` (EXIT 0, nada gravado):** **57 URLs** testadas, **57
  distintas** (0 duplicadas), **7** fluxos HLS ao vivo (Canal Jejum, TV
  Templo, TV Universal, Rede Aleluia (Rádio), Unifé TV, Palavra Amiga (12h)
  e Escola da Fé Inteligente (17h30)), **7** gravações encerradas ainda
  reproduzíveis, **43** fora do ar agora (9 programas agendados com URL
  oficial + 34 masters publicados com variantes em 404), **0 falhas
  temporárias** e **57/57 logos** válidos.
* **Validação estrutural e idempotência:** 57 pares `#EXTINF`↔URL, cabeçalho
  `#EXTM3U`, 57/57 com `tvg-logo` https e 57 URLs distintas — playlist
  válida. Nenhuma alteração de código em `update_univervideo.py` foi
  necessária (regra 20: o script existente já cobre todas as regras e não foi
  criada duplicata). **Workflows em `.github/workflows/` não foram tocados.**

### Execução de 30/12/2026 (15h50–16h10 UTC) — reconfirmação e verificação

* **Endpoints reconferidos diretamente (fora do script):**
  `watch-stream/tv-templo` confirmou `title: "TV Templo"`, `hls_url`
  `https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
  e o logotipo oficial no CDN; `stream/list?type=1` devolveu **6 itens**
  (4 canais 24h + "Palavra Amiga (12h)" e "Escola da Fé Inteligente
  (17h30)", agora no ar).
* **Execução do script (EXIT 0):** descoberta de **20 canais/programas**
  (5 contínuos + 15 agendados), `Cobertura da grade oficial: 18/18
  endereços oficiais na playlist final`; **57 canais**, **57 URLs
  distintas** (0 duplicadas), **57/57 tvg-logo** oficiais e válidos,
  **57/57 canais da playlist anterior preservados** (0 removidos, 0
  `[SUBSTITUIDO]`, 0 falhas temporárias). A playlist gravada é idempotente:
  o único diff em relação ao commit anterior é a reordenação de **Fogo &
  Poder (11h)**, **Morning Show (7h)** e **Inteligência e Fé com Renato
  Cardoso (8h)** para a ordem atual da página "Ao Vivo".
* **`--verify-only` (EXIT 0, nada gravado):** **57 URLs** testadas, **57
  distintas** (0 duplicadas), **7** fluxos HLS ao vivo, **7** gravações
  encerradas ainda reproduzíveis, **43** fluxos fora do ar agora com
  manifesto oficial publicado (variantes em 404 — programas fora do
  horário), **0 falhas temporárias** e **57/57 logos** válidos.
* **Checagem estrutural independente:** 57 `#EXTINF`, 57 URLs, 57
  distintas, 57 com `tvg-logo="https://…"` — playlist válida para o
  validador do workflow. Nenhuma alteração de código foi necessária;
  **workflows em `.github/workflows/` não foram tocados.**

### Execução de 31/12/2026 (05h05–05h08 UTC) — 60 canais, cobertura confirmada

* **Fontes reconsultadas fora do script (regras 1–6):**
  * `watch-stream/tv-templo` devolveu `title: "TV Templo"`, `hls_url:
    https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
    (o mesmo da referência do prompt) e o logotipo oficial
    `new_thumbnail_images.default.to` (`gudsho-upload-new_thumbnail_images/
    30-10-2026/1793389960378-blob.jpg`), o mesmo gravado na playlist; o
    master da TV Templo responde HTTP 200 `application/vnd.apple.mpegurl`
    começando com `#EXTM3U`.
  * **Cruzamento independente** de `stream/list?type=1,2,3`, `/live`
    (`sessionList`) e das fileiras da página `br-ao-vivo` (pageId
    `6ac2f10694f37355e8e5c860`, `country=BR`): **28 slugs oficiais**
    descobertos, **nenhum `hls_url` fora da playlist** (0 ausentes); a
    página `br-ao-vivo` tinha **17 itens, todos com endereço HLS**.
* **Execução do script (EXIT 0):** descoberta oficial de **27 canais**
  (7 canais contínuos + 20 programas agendados), `Cobertura da grade
  oficial: 23/23 endereços oficiais na playlist final`; **60 canais**,
  **60 URLs distintas** (0 duplicadas), **60/60 tvg-logo** oficiais e
  válidos, **60/60 canais da playlist anterior preservados** (0 removidos,
  0 `[SUBSTITUIDO]`, 0 falhas temporárias), **61 links testados** na
  própria execução. Dois programas foram republicados para hoje na mesma
  entrada: **Palavra Amiga (23h)** → `.../programas31122/master.m3u8` e
  **Fala Que Eu Te Escuto (0h45)** → `.../programas0101/master.m3u8`
  (os endereços de 30/12 saíram; nenhum canal foi perdido).
* **Verificação independente dos 60 links (regra 9, fora do script):**
  requisição paralela de todas as URLs com UA/Referer do site — **52
  devolvem `#EXTM3U` válido (HTTP 200)** agora; as **8** restantes são
  `HTTP 404` e são exatamente os endereços **oficiais** dos programas que
  vão ao ar hoje/amanhã (`templo3112`, `tvtemplouniver3112`,
  `tvtemplouniver31121`, `programas31121`, `programas31122`, `tsingles3112`,
  `tsespanhol3112`, `programas0101`) — publicados pelo CMS e mantidos
  conforme a regra 16 (não são link morto nem falha do canal).
* **Validação estrutural:** **60 pares `#EXTINF`↔URL**, cabeçalho `#EXTM3U`,
  **60/60 com `tvg-logo="https://…"`**, 60 URLs distintas, sem BOM e com
  finais de linha LF — playlist estruturalmente válida. Os **5 títulos
  repetidos** (Estudo da Palavra de Deus (20h) ×3, Encontro com Deus (9h30)
  ×3, Terapia do Amor (18h) ×2) são fluxos oficiais distintos em caminhos
  ou hosts diferentes (português/espanhol/inglês), não duplicatas.
* **Script (`update_univervideo.py`):** sem alteração de código — a
  execução atual provou idempotência e cobertura; criar um segundo script
  seria duplicata desnecessária. **Workflows em `.github/workflows/` não
  foram tocados.**

### Execução de 01/01/2027 (05h20 UTC) — 60 canais preservados e logo atualizado

* **Fontes reconsultadas fora do script (regras 1–6):**
  `watch-stream/tv-templo` confirmou `title: "TV Templo"`, `hls_url`
  `https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
  e o logotipo oficial no CDN; `stream/list?type=1,2,3` e `/live`
  (`sessionList`) devolveram **4** canais 24h com `hls_url` (Canal Jejum,
  TV Templo, TV Universal, Rede Aleluia (Rádio)) e **0 `hls_url` fora da
  playlist**; a Unifé TV segue vinda da página `br-ao-vivo` (page builder).
* **Execução do script (EXIT 0):** descoberta oficial de **13 canais**
  (5 contínuos + 8 programas agendados), `Cobertura da grade oficial:
  13/13 endereços oficiais na playlist final`; **60 canais**, **60 URLs
  distintas** (0 duplicadas), **60/60 tvg-logo** oficiais e válidos,
  **60/60 canais da playlist anterior preservados** (0 removidos,
  0 `[SUBSTITUIDO]`, 0 falhas temporárias), **60 links testados**.
  A única alteração de conteúdo foi o logotipo oficial de **Fala Que Eu
  Te Escuto (0h45)** para a imagem publicada em 01-01-2027 e a
  reordenação de 4 entradas (Fala Que Eu Te Escuto (0h45), Night Vigil
  of Honour, Virada da Honra e Vigília da Honra) para acompanhar a ordem
  atual da página "Ao Vivo" — nenhum canal foi adicionado, removido ou
  duplicado.
* **`--verify-only` (EXIT 0, nada gravado):** **60 URLs** testadas,
  **60 distintas** (0 duplicadas), **5** fluxos HLS ao vivo, **7**
  gravações encerradas ainda reproduzíveis, **48** fluxos fora do ar
  agora com manifesto oficial publicado, **0 falhas temporárias** e
  **60/60 logos** válidos.
* **Validação estrutural:** 60 pares `#EXTINF`↔URL, cabeçalho `#EXTM3U`,
  60/60 com `tvg-logo="https://…"`, 60 URLs distintas — playlist
  estruturalmente válida.
* **Script (`update_univervideo.py`):** sem alteração de código — a
  execução atual provou cobertura e idempotência; criar um segundo script
  seria duplicata desnecessária. **Workflows em `.github/workflows/` não
  foram tocados.**

### Execução de 02/01/2027 (04h55–05h25 UTC) — 62 canais, cobertura 17/17 e
### melhoria no diagnóstico de canais oficiais sem fluxo

* **Fontes reconsultadas fora do script (regras 1–6):**
  * `watch-stream/tv-templo` devolveu `title: "TV Templo"`, `hls_url:
    https://644398c.ha.azioncdn.net/primary/tvtemplo_480p.sdp/playlist.m3u8`
    (o mesmo da referência do prompt) e o logotipo oficial no CDN; o master
    responde **HTTP 200** `application/vnd.apple.mpegurl` com `#EXTM3U`.
  * Listas da API: `stream/list?type=1` → **4 slugs** (Rede Aleluia,
    Fala Que Eu Te Escuto, TV Templo, TV Universal), `stream/list` (sem
    `type`) → **7**, `type=3` → **0** e `/live` (`sessionList`) → **17
    itens/17 slugs**; os 17 consultados um a um em `watch-stream/<slug>`.
  * **Cruzamento independente** dos menus de 10 países do page builder →
    **36 páginas**, fileiras paginadas em duas dimensões → **12 endereços
    HLS publicados hoje**, todos já na playlist (**0 ausentes**): TV Templo,
    TV Universal, Rede Aleluia (Rádio), Unifé TV e os programas da página
    `br-ao-vivo` (Fala Que Eu Te Escuto, Ensino da fé, The Love School,
    Jejum Coletivo, Reunião dos Discípulos em pt/es/en e Morning Show).
* **Execução do script (EXIT 0):** descoberta oficial de **17 canais**
  (5 contínuos + 12 agendados), `Cobertura da grade oficial: 17/17
  endereços oficiais na playlist final`; **62 canais**, **62 URLs testadas**
  e **62 URLs distintas** (0 duplicadas), **62/62 tvg-logo** oficiais e
  válidos, **62/62 canais da playlist anterior preservados** (0 removidos,
  0 `[SUBSTITUIDO]`, 0 falhas temporárias). Dois fluxos oficiais seguem
  publicados como **gravação** (`[GRAVADO]`) e **3** estavam **ao vivo**;
  **7** programas agendados ainda sem sinal (URL oficial mantida) e **43**
  fluxos com master publicado e variantes em 404.
* **Verificação independente dos 62 links (regra 9, fora do script):**
  requisição paralela de todas as URLs com UA/Referer do site — **55
  devolvem `#EXTM3U` (HTTP 200)** e **7** retornam `HTTP 404`, sendo
  exatamente os endereços **oficiais** dos programas que vão ao ar hoje
  (Jejum Coletivo 7h, Morning Show 7h, Ensino da fé 9h30, The Love School
  12h, Reunião dos Discípulos em pt/es/en) — publicados pelo CMS e mantidos
  conforme a regra 16. Sonda individual dos 5 canais contínuos: **3 AO VIVO
  com segmentos reproduzíveis** (TV Universal, Rede Aleluia (Rádio) e
  Unifé TV), **Fala Que Eu Te Escuto (0h45)** com playlist fechada
  (`#EXT-X-ENDLIST`, exibição encerrada) e **TV Templo** com o master
  publicado mas a `chunklist` devolvendo **404 em três tentativas** — o
  encoder da TV Templo está fora do ar neste instante; o endereço oficial
  é preservado conforme as regras 14/16 e volta a tocar sozinho quando o
  sinal regressar.
* **Canal fora da grade oficial:** a **Canal Jejum**
  (`canaldojejum/playlist.m3u8`) não aparece hoje em nenhuma fonte (nem
  nas três listas da API, nem em nenhuma das 36 páginas) — continua
  **preservada** na playlist, com o master HLS ainda publicado.
* **Melhoria no `update_univervideo.py` (regra 20, mesmo arquivo):**
  `discover_channels()` passou a devolver uma terceira lista com os slugs
  oficiais que **nenhuma** fonte relacionou a um endereço HLS (nem a
  playlist anterior), e `run()` os imprime no resumo como
  `AVISO: N canal(is) oficial(is) sem endereço HLS em nenhuma fonte
  (fluxo ainda não publicado)`, com título e `slug`. Antes esses slugs só
  apareciam como aviso no meio do log e a checagem de cobertura — que
  compara apenas endereços — acusava tudo certo, deixando uma ausência
  oficial invisível no resumo publicado pelo GitHub Actions. Testado em
  checkout limpo (`--playlist` apontando para arquivo novo): o resumo
  listou **6 slugs** (Fala Que Eu Te Escuto, Sessão do Descarrego, Palavra
  Amiga 23h/12h, Live FJU e Fogo & Poder), exatamente os que só têm
  endereço na playlist existente. Nenhuma outra regra foi alterada.
* **Validação estrutural:** **62 pares `#EXTINF`↔URL**, cabeçalho `#EXTM3U`,
  **62/62 com `tvg-logo="https://…"`**, 62 URLs distintas, sem BOM e com
  finais de linha LF — playlist estruturalmente válida. A única diferença
  em relação ao commit anterior é a **reordenação** de duas entradas
  (Canal Jejum, agora fora da grade oficial, e Fala Que Eu Te Escuto, que
  saiu do ar) — nenhum canal foi adicionado, removido ou duplicado.
* **Rotas do site:** `/pt/br-ao-vivo` segue respondendo **HTTP 404** (a
  página está em `/pt/live`, 200) e o aviso correspondente continua sendo
  emitido a cada execução; as fileiras continuam vindo do page builder
  (`pageId 6ac2f10694f37355e8e5c860`).
* **Workflows em `.github/workflows/` não foram tocados.**
