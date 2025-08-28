import discord
import os
from discord.ext import commands, tasks
from dotenv import load_dotenv
from keep_alive import keep_alive
import colorsys

load_dotenv()
token = os.getenv('DISCORD_TOKEN')

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

def chunk_text(text, chunk_size=1900):
    """
    Découpe une longue chaîne de caractères en morceaux plus petits.
    """
    return [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]

webhooks_perso = {}

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f'Connecté en tant que {bot.user}')
    print('Le bot est prêt à utiliser les commandes slash.')

@bot.tree.command(
    name="get_messages_du_salon",
    description="Récupère et concatène tous les messages d'un salon."
)
@discord.app_commands.describe(
    salon="Le salon dont il faut lire les messages."
)
async def get_messages_command(interaction: discord.Interaction, salon: discord.TextChannel):
    await interaction.response.defer()

    try:
        messages = []
        async for message in salon.history(limit=None):
            messages.append(message.content)

        if not messages:
            await interaction.followup.send(f"Je n'ai trouvé aucun message dans {salon.mention}.")
            return

        messages.reverse()
        messages_concatenees = " ".join(messages)
        message_chunks = chunk_text(messages_concatenees)

        header = f"**Messages de {salon.mention} :**"
        
        await interaction.followup.send(f"{header}\n```\n{message_chunks[0]}\n```")

        for chunk in message_chunks[1:]:
            await interaction.channel.send(f"```\n{chunk}\n```")
            
    except discord.Forbidden:
        await interaction.followup.send(f"Je n'ai pas la permission de lire les messages dans {salon.mention}.")
    except Exception as e:
        await interaction.followup.send(f"Une erreur s'est produite : {e}")

@bot.tree.command(
    name="creer-profil-webhook",
    description="Crée un profil de message personnalisé via un webhook avec un nom et un avatar."
)
@discord.app_commands.describe(
    nom_profil="Le nom du profil à créer.",
    salon="Le salon où le webhook sera créé.",
    avatar_url="URL de l'avatar du profil (facultatif)."
)
async def creer_profil_webhook(interaction: discord.Interaction, nom_profil: str, salon: discord.TextChannel, avatar_url: str = None):
    await interaction.response.defer(ephemeral=True)

    if nom_profil in webhooks_perso:
        await interaction.followup.send(f"Un profil nommé `{nom_profil}` existe déjà.")
        return

    try:
        webhook = await salon.create_webhook(name=nom_profil)
        webhooks_perso[nom_profil] = {"webhook": webhook, "avatar_url": avatar_url}
        await interaction.followup.send(f"Le profil `{nom_profil}` a été créé avec succès dans le salon {salon.mention}. Vous pouvez maintenant l'utiliser pour envoyer des messages.")
    except discord.Forbidden:
        await interaction.followup.send("Je n'ai pas la permission de créer des webhooks dans ce salon.")
    except Exception as e:
        await interaction.followup.send(f"Une erreur est survenue lors de la création du webhook : {e}")

async def autocomplete_profils(interaction: discord.Interaction, current: str):
    return [
        discord.app_commands.Choice(name=profil_name, value=profil_name)
        for profil_name in webhooks_perso.keys()
        if current.lower() in profil_name.lower()
    ]

@bot.tree.command(
    name="envoyer-message-profil",
    description="Envoie un message en utilisant un profil personnalisé."
)
@discord.app_commands.describe(
    nom_profil="Le nom du profil à utiliser (choisissez dans la liste).",
    salon_cible="Le salon où le message sera envoyé.",
    message="Le contenu du message."
)
@discord.app_commands.autocomplete(nom_profil=autocomplete_profils)
async def envoyer_message_profil(interaction: discord.Interaction, nom_profil: str, salon_cible: discord.TextChannel, message: str):
    await interaction.response.defer(ephemeral=True)

    if nom_profil not in webhooks_perso:
        await interaction.followup.send(f"Le profil `{nom_profil}` n'existe pas. Veuillez le créer d'abord avec la commande `/creer-profil-webhook`.")
        return

    webhook_info = webhooks_perso[nom_profil]
    webhook = webhook_info["webhook"]
    avatar_url = webhook_info["avatar_url"]

    if avatar_url is None:
        avatar_url = bot.user.avatar.url

    try:
        if webhook.channel_id != salon_cible.id:
            webhooks = await salon_cible.webhooks()
            webhook_found = discord.utils.get(webhooks, name=nom_profil)
            if webhook_found:
                webhook = webhook_found
            else:
                await interaction.followup.send(f"Le profil `{nom_profil}` ne peut pas être utilisé dans ce salon car il a été créé dans {webhook.channel.mention}. Vous devez créer un nouveau profil dans ce salon si vous voulez l'utiliser ici.")
                return

        await webhook.send(
            message,
            username=nom_profil,
            avatar_url=avatar_url,
        )
        await interaction.followup.send("Message envoyé avec succès !", ephemeral=True)
    except discord.NotFound:
        del webhooks_perso[nom_profil]
        await interaction.followup.send(f"Le webhook pour le profil `{nom_profil}` n'existe plus. Il a été supprimé de la liste.")
    except Exception as e:
        await interaction.followup.send(f"Une erreur est survenue lors de l'envoi du message : {e}")

@bot.tree.command(
    name="supprimer-profil-webhook",
    description="Supprime un profil de message webhook."
)
@discord.app_commands.describe(
    nom_profil="Le nom du profil à supprimer."
)
@discord.app_commands.autocomplete(nom_profil=autocomplete_profils)
async def supprimer_profil_webhook(interaction: discord.Interaction, nom_profil: str):
    await interaction.response.defer(ephemeral=True)

    if nom_profil not in webhooks_perso:
        await interaction.followup.send(f"Le profil `{nom_profil}` n'existe pas.")
        return

    webhook_info = webhooks_perso[nom_profil]
    webhook = webhook_info["webhook"]

    try:
        await webhook.delete()
        del webhooks_perso[nom_profil]
        await interaction.followup.send(f"Le profil `{nom_profil}` a été supprimé avec succès.")
    except discord.NotFound:
        del webhooks_perso[nom_profil]
        await interaction.followup.send(f"Le webhook pour le profil `{nom_profil}` n'existait plus sur Discord. Il a été retiré de la liste.")
    except discord.Forbidden:
        await interaction.followup.send("Je n'ai pas la permission de supprimer ce webhook.")
    except Exception as e:
        await interaction.followup.send(f"Une erreur est survenue lors de la suppression du webhook : {e}")

rainbow_roles = {}

@tasks.loop(seconds=3.0)
async def change_role_color():
    for guild_id in list(rainbow_roles.keys()):
        try:
            role_info = rainbow_roles[guild_id]
            role = role_info["role"]
            current_hue = role_info["current_hue"]
            
            current_hue += 0.025
            if current_hue >= 1.0:
                current_hue = 0.0
            
            rgb = colorsys.hsv_to_rgb(current_hue, 1.0, 1.0)
            r, g, b = [int(x * 255) for x in rgb]
            new_color = discord.Color.from_rgb(r, g, b)
            
            await role.edit(color=new_color)
            
            role_info["current_hue"] = current_hue
            
        except KeyError:
            continue
        except discord.Forbidden:
            print(f"Erreur de permission: impossible de modifier le rôle {role.name}")
            del rainbow_roles[guild_id]
        except Exception as e:
            print(f"Erreur inattendue: {e}")

@bot.tree.command(name="creer-rainbow-role", description="Applique un effet arc-en-ciel à un rôle existant.")
@discord.app_commands.describe(role="Le rôle à qui appliquer l'effet arc-en-ciel.")
@discord.app_commands.default_permissions(manage_roles=True)
async def create_rainbow_role(interaction: discord.Interaction, role: discord.Role):
    guild_id = interaction.guild.id
    
    if role.id == interaction.guild.me.top_role.id:
        await interaction.response.send_message("Je ne peux pas m'appliquer l'effet arc-en-ciel à moi-même.", ephemeral=True)
        return

    if guild_id in rainbow_roles:
        await interaction.response.send_message("Un effet arc-en-ciel est déjà actif sur un rôle. Utilisez `/arreter-rainbow-role` pour l'arrêter.", ephemeral=True)
        return
        
    if role.position >= interaction.guild.me.top_role.position:
        await interaction.response.send_message(f"Je ne peux pas modifier le rôle **{role.name}** car il est au-dessus de mon rôle dans la hiérarchie. Veuillez le déplacer en dessous de mon rôle pour que je puisse le modifier.", ephemeral=True)
        return
    
    try:
        rainbow_roles[guild_id] = {"role": role, "current_hue": 0.0}
        
        if not change_role_color.is_running():
            change_role_color.start()
        
        await interaction.response.send_message(f"Le rôle **{role.name}** a désormais un cycle de couleurs arc-en-ciel ! 🌈", ephemeral=True)
    
    except discord.Forbidden:
        await interaction.response.send_message("Je n'ai pas la permission de gérer les rôles. Assurez-vous que mon rôle est au-dessus du rôle que vous essayez de modifier.", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"Une erreur s'est produite : {e}", ephemeral=True)

@bot.tree.command(name="arreter-rainbow-role", description="Arrête le cycle de couleurs et retire l'effet du rôle.")
@discord.app_commands.default_permissions(manage_roles=True)
async def stop_rainbow_role(interaction: discord.Interaction):
    guild_id = interaction.guild.id
    
    if guild_id not in rainbow_roles:
        await interaction.response.send_message("Il n'y a pas de rôle arc-en-ciel actif sur ce serveur.", ephemeral=True)
        return
    
    del rainbow_roles[guild_id]
    
    if not rainbow_roles:
        change_role_color.stop()
    
    await interaction.response.send_message("L'effet arc-en-ciel a été retiré du rôle et le cycle de couleurs a été arrêté.", ephemeral=True)

keep_alive()
bot.run(token)