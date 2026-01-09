import asyncio
import discord
from discord.ext import commands
from discord import FFmpegPCMAudio
from discord.ui import View, Select
import yt_dlp
from urllib.parse import urlparse
from credentials import TOKEN


TOKEN =TOKEN

# Estruturas de dados para estado do bot
queues = {}  # { guild_id: [song_info, ...], ... }
active_effects = {} # { guild_id: "effect_name", ... }

# Dicionário de efeitos de áudio e seus filtros FFmpeg
EFFECTS = {
    "off": "",
    "bassboost": "bass=g=12",
    "nightcore": "atempo=1.25,asetrate=44100*1.25",
    "slowed_reverb": "atempo=0.9",
    "8d": "apulsator=hz=0.1",
    "vaporwave": "atempo=0.85,asetrate=44100*0.9,aecho=0.8:0.8:60:0.4"
}

# Configurações do yt-dlp
ydl_opts = {
    'format': 'bestaudio/best',
    'quiet': True,
    'no_warnings': True,
    'default_search': 'ytsearch',
    'source_address': '0.0.0.0',
    'noplaylist': True,
}

# Opções base do FFmpeg (sem efeitos)
FFMPEG_OPTIONS = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn'
}

# Inicializar bot com as permissões (intents) necessárias
intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True
bot = commands.Bot(command_prefix='!', intents=intents)

# ==================== FUNÇÕES DE DEBUG ====================
def debug_print(label, message):
    """Função para debug organizado"""
    print(f"\n{'='*60}\n🔍 DEBUG: {label}\n{'='*60}\n{message}\n{'='*60}\n")

# ==================== COMPONENTES DE UI (INTERFACE) ====================

class RemoveSongSelect(Select):
    """Componente Select para escolher quais músicas remover."""
    def __init__(self, options, author_id):
        super().__init__(
            placeholder="Escolha as músicas para remover...",
            min_values=1,
            max_values=len(options),
            options=options
        )
        self.author_id = author_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("❌ Você não pode usar este menu.", ephemeral=True)
            return

        guild_id = interaction.guild.id
        indices_to_remove = sorted([int(v) for v in self.values], reverse=True)
        
        removed_count = 0
        for index in indices_to_remove:
            try:
                queues[guild_id].pop(index)
                removed_count += 1
            except IndexError:
                pass # Ignora se o índice não existir mais

        view = self.view
        view.clear_items()
        await interaction.response.edit_message(content=f"✅ {removed_count} música(s) removida(s) da fila.", view=view)

class RemoveSongView(View):
    """View que contém o Select para remover músicas."""
    def __init__(self, queue, author_id, timeout=120):
        super().__init__(timeout=timeout)
        self.message = None
        
        options = []
        # Lista apenas as musicas da fila (a partir do índice 1)
        for i, song in enumerate(queue[1:], start=1):
            if i >= 25: break # Limite de 25 opções no menu
            options.append(
                discord.SelectOption(
                    label=f"{i}. {song['title'][:80]}", # Trunca títulos longos
                    description=f"Duração: {song['duration']}",
                    value=str(i)
                )
            )
        
        if options:
            self.add_item(RemoveSongSelect(options, author_id))

    async def on_timeout(self):
        self.clear_items()
        if self.message:
            await self.message.edit(content="Menu para remover músicas expirou.", view=self)

# ==================== FUNÇÕES AUXILIARES DE MÚSICA ====================

async def get_youtube_info(query):
    """Busca informações de uma música/vídeo no YouTube."""
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=False)
            if 'entries' in info:
                info = info['entries'][0]
            
            return {
                'title': info.get('title', 'Título Desconhecido'),
                'duration': info.get('duration_string', 'N/A'),
                'url': info.get('webpage_url', ''),
                'info': info
            }
    except Exception as e:
        debug_print("GET_YOUTUBE_INFO ERROR", f"Query: {query}\nErro: {e}")
        return None

async def get_audio_url(song_info):
    """Extrai a URL do stream de áudio do dicionário de informações."""
    try:
        return song_info['info']['url']
    except KeyError:
        return song_info.get('url')
    except Exception as e:
        debug_print("GET_AUDIO_URL ERROR", f"Erro: {e}")
        return None

# ==================== SISTEMA DE FILA E REPRODUÇÃO ====================

async def play_next_song(ctx):
    """Toca a próxima música da fila, aplicando os efeitos ativos."""
    guild_id = ctx.guild.id
    if guild_id in queues and queues[guild_id]:
        song = queues[guild_id][0]
        
        audio_url = await get_audio_url(song)
        if not audio_url:
            await ctx.send(f"❌ Erro ao obter stream para **{song['title']}**. Pulando.")
            queues[guild_id].pop(0)
            await play_next_song(ctx)
            return

        voice_client = ctx.voice_client
        if voice_client and voice_client.is_connected():
            dynamic_ffmpeg_options = FFMPEG_OPTIONS.copy()
            filter_string = "volume=0.25"
            current_effect = active_effects.get(guild_id, "off")
            if current_effect != "off" and current_effect in EFFECTS:
                filter_string += f",{EFFECTS[current_effect]}"
            dynamic_ffmpeg_options['options'] += f' -filter:a "{filter_string}"'
            debug_print("FFMPEG OPTIONS", f"Using: {dynamic_ffmpeg_options['options']}")

            player = FFmpegPCMAudio(audio_url, **dynamic_ffmpeg_options)
            voice_client.play(player, after=lambda e: on_song_end(e, ctx))
            await ctx.send(f"🎶 Tocando agora: **{song['title']}** (`Efeito: {current_effect}`)")
    else:
        debug_print("QUEUE EMPTY", "A fila de reprodução terminou.")
        await ctx.send("✅ Fila de reprodução terminada.")

def on_song_end(error, ctx):
    """Callback executado quando uma música termina para tocar a próxima."""
    if error:
        debug_print("ON_SONG_END ERROR", f"Erro na reprodução: {error}")
    guild_id = ctx.guild.id
    if guild_id in queues and queues[guild_id]:
        queues[guild_id].pop(0)
    coro = play_next_song(ctx)
    asyncio.run_coroutine_threadsafe(coro, bot.loop)

async def manage_play_command(ctx, query, add_to_front):
    """Função unificada para gerenciar os comandos 'play' e 'playnext'."""
    if not ctx.author.voice:
        await ctx.send("❌ Você precisa estar em um canal de voz!")
        return
    voice_channel = ctx.author.voice.channel
    voice_client = ctx.voice_client
    try:
        if voice_client is None:
            voice_client = await voice_channel.connect()
        elif voice_client.channel != voice_channel:
            await voice_client.move_to(voice_channel)
    except Exception as e:
        debug_print("CONNECTION/MOVE ERROR", f"Erro: {e}")
        await ctx.send(f"❌ Erro ao conectar/mover: {e}")
        return
    await ctx.send(f"🔍 Buscando: `{query}`...")
    song = await get_youtube_info(query)
    if not song:
        await ctx.send("❌ Não encontrei um resultado para sua busca.")
        return
    guild_id = ctx.guild.id
    if guild_id not in queues:
        queues[guild_id] = []
    
    if add_to_front:
        # Insere na posição 1, logo depois da música que está tocando
        if queues[guild_id]:
            queues[guild_id].insert(1, song)
        else:
            queues[guild_id].append(song)
        await ctx.send(f"✅ Adicionado como próximo da fila: **{song['title']}**")
    else:
        queues[guild_id].append(song)
        await ctx.send(f"✅ Adicionado ao final da fila: **{song['title']}**")

    if not voice_client.is_playing() and not voice_client.is_paused():
        await play_next_song(ctx)

# ==================== COMANDOS DO BOT ====================

@bot.command(name='play', aliases=['p'])
async def play_command(ctx, *, query: str):
    """Toca uma música ou a adiciona ao final da fila."""
    await manage_play_command(ctx, query, add_to_front=False)

@bot.command(name='playnext', aliases=['pn'])
async def playnext_command(ctx, *, query: str):
    """Adiciona uma música como a próxima da fila."""
    await manage_play_command(ctx, query, add_to_front=True)

@bot.command(name='effect', aliases=['fx'])
async def effect_command(ctx, effect_name: str = 'off'):
    """Aplica um efeito de áudio na próxima música. Efeitos: off, bassboost, nightcore, slowed_reverb, 8d, vaporwave"""
    guild_id = ctx.guild.id
    effect_name = effect_name.lower()
    if effect_name not in EFFECTS:
        valid_effects = ", ".join(EFFECTS.keys())
        await ctx.send(f"❌ Efeito inválido. Use um dos: `{valid_effects}`")
        return
    active_effects[guild_id] = effect_name
    await ctx.send(f"✅ Efeito `{effect_name}` ativado. Será aplicado na próxima música.")

@bot.command(name='skip', aliases=['s'])
async def skip_command(ctx):
    """Pula a música que está tocando."""
    voice_client = ctx.voice_client
    if voice_client and (voice_client.is_playing() or voice_client.is_paused()):
        await ctx.send("⏭️ Pulando música...")
        voice_client.stop()
    else:
        await ctx.send("❌ Não há nada tocando para pular.")

@bot.command(name='remove', aliases=['rm'])
async def remove_command(ctx):
    """Mostra um menu interativo para remover músicas da fila."""
    guild_id = ctx.guild.id
    if guild_id not in queues or len(queues[guild_id]) < 2:
        await ctx.send("ℹ️ Não há músicas na fila para remover.")
        return
    
    view = RemoveSongView(queues[guild_id], ctx.author.id)
    message = await ctx.send("👇 Escolha no menu as músicas que deseja remover da fila:", view=view)
    view.message = message

@bot.command(name='queue', aliases=['q'])
async def queue_command(ctx):
    """Mostra a fila de músicas."""
    guild_id = ctx.guild.id
    if guild_id not in queues or not queues[guild_id]:
        await ctx.send("ℹ️ A fila está vazia.")
        return
    embed = discord.Embed(title="🎵 Fila de Reprodução", color=discord.Color.blue())
    current_song = queues[guild_id][0]
    current_effect = active_effects.get(guild_id, "off")
    embed.add_field(name="Tocando Agora", value=f"**{current_song['title']}** ({current_song['duration']})\n`Efeito: {current_effect}`", inline=False)
    if len(queues[guild_id]) > 1:
        next_songs = ""
        for i, song in enumerate(queues[guild_id][1:11], start=1):
            next_songs += f"`{i}.` **{song['title']}** ({song['duration']})\n"
        embed.add_field(name="Próximas na Fila", value=next_songs, inline=False)
    if len(queues[guild_id]) > 11:
        embed.set_footer(text=f"... e mais {len(queues[guild_id]) - 11} música(s).")
    await ctx.send(embed=embed)

@bot.command(name='leave', aliases=['disconnect', 'stop'])
async def leave_command(ctx):
    """Limpa a fila, reseta os efeitos e desconecta o bot."""
    guild_id = ctx.guild.id
    voice_client = ctx.voice_client
    if guild_id in queues:
        queues[guild_id] = []
    if guild_id in active_effects:
        active_effects.pop(guild_id)
    if voice_client and voice_client.is_connected():
        await voice_client.disconnect()
        await ctx.send("👋 Desconectado. A fila e os efeitos foram limpos.")
    else:
        await ctx.send("❌ Não estou em um canal de voz.")

# ==================== EVENTOS DO BOT ====================

@bot.event
async def on_ready():
    """Evento executado quando o bot está online e pronto."""
    debug_print("BOT READY", f"Bot online como: {bot.user}")
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.listening,
        name="a humanidade vai ficar sem água e o ribas ta ficando sem memória RAM"
    ))

@bot.event
async def on_command_error(ctx, error):
    """Tratamento global de erros de comando."""
    if isinstance(error, commands.CommandNotFound):
        return
    debug_print("COMMAND ERROR", f"Comando '{ctx.command}' falhou.\nErro: {error}")
    await ctx.send(f"❌ Ocorreu um erro: {error}")

# ==================== EXECUÇÃO PRINCIPAL ====================
if __name__ == "__main__":
    print("\n" + "="*70 + "\n🎵 BOT DE MÚSICA COM FILA E EFEITOS\n" + "="*70)
    print(f"\n🔧 Comandos: !play, !playnext, !skip, !queue, !leave, !effect, !remove\n")
    try:
        bot.run(TOKEN)
    except discord.errors.LoginFailure:
        debug_print("LOGIN ERROR", "Token inválido! Verifique se está correto.")
    except Exception as e:
        debug_print("STARTUP ERROR", f"Erro ao iniciar o bot: {e}")