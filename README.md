# UnderValdoTutsTuts
Projeto pessoal de um bot de música para Discord que toca músicas do YouTube,pq o que eu usava tava dando problema.

## Funcionalidades
Toca músicas direto do YouTube com suporte a fila e efeitos de áudio. Comandos simples da mensagem para controlar tudo

## Pré-requisitos
Python 3.8 ou superior.
FFmpeg instalado (com path)
Token de um bot do Discord.
Internet funcionando

## Configuração
1. Instale dependências: pip install -r requirements.txt
2. Crie arquivo credentials.py com TOKEN="COLOCA_O_TOKEN_AQUI"
3. Adicione bot ao servidor Discord com permissões de voz e mensagens.
4. só rodar o bot.py e ser feliz.

## Comandos
!play <música>: Toca música ou adiciona à fila. Alias: !p  
~~!playnext <música>: Adiciona como próxima. Alias: !pn~~ BUG, devido a implementação porca do gemini, o comando ta so duplicando a musica anterior.  
!skip: Pula música. Alias: !s  
!queue: Mostra fila. Alias: !q  
!remove: Menu para remover músicas da fila. Alias: !rm  
!effect <efeito>: Aplica efeito (off, bassboost, nightcore, slowed_reverb, 8d, vaporwave). Alias: !fx  
!stop: Desconecta e limpa tudo. Alias: !leave  

## Sugestões de Melhoria
- Detecção de links automaticamente (pra achar a música mais rápida ao invés de pesquisar o link e ai sim selecionar)
- Arrumar o !playnext para adicionar músicas favoritas no topo da fila.
- Customizar bass boost com valores digitaveis na mensagem, e caso nao tenha utilizar o valor padrão ja definido.
- Efeito de Equalizador, mas tem que verificar a viabilidade e a customização mesmo sendo simples ex "graves medios e agudos"
- Scrobble no LastFm (Tem que ver a viabilidade tb)
