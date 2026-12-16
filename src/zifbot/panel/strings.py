"""Every text the panel shows, in one place. One language: French."""

from zifbot.events import BotState

APP_TITLE = "ZifBot · panneau de contrôle"
APP_NAME = "ZifBot"

# ── Navigation ─────────────────────────────────────────────────────────
NAV_HOME = "Accueil"
NAV_CONFIG = "Configuration"
NAV_SERVERS = "Serveurs"
NAV_TERMINAL = "Terminal"

# ── Bot states ─────────────────────────────────────────────────────────
STATE_TITLE = {
    BotState.STOPPED: "Hors ligne",
    BotState.CONNECTING: "Connexion…",
    BotState.ONLINE: "En ligne",
    BotState.STOPPING: "Arrêt…",
    BotState.ERROR: "Erreur",
}
STATE_HINT = {
    BotState.STOPPED: "Le bot est arrêté.",
    BotState.CONNECTING: "Connexion à Discord en cours.",
    BotState.ONLINE: "Le bot répond sur Discord.",
    BotState.STOPPING: "Le bot se déconnecte.",
    BotState.ERROR: "Le bot s'est arrêté. Le détail est dans le terminal.",
}
SIDEBAR_STATE = {
    BotState.STOPPED: "Bot hors ligne",
    BotState.CONNECTING: "Connexion…",
    BotState.ONLINE: "Bot en ligne",
    BotState.STOPPING: "Arrêt…",
    BotState.ERROR: "Bot en erreur",
}
START_BOT = "Démarrer le bot"
STOP_BOT = "Arrêter le bot"

# ── Home ───────────────────────────────────────────────────────────────
HOME_SUBTITLE = "Vue d'ensemble de votre bot."
STAT_UPTIME = "Temps de fonctionnement"
STAT_LATENCY = "Latence (ms)"
STAT_SERVERS = "Serveurs"
STAT_COMMANDS = "Commandes Discord depuis le démarrage"
NO_VALUE = "—"
QUICK_ACCESS = "Accès rapides"
OPEN_CONFIG = "Configurer le bot"
OPEN_TERMINAL = "Ouvrir le terminal"
LOCK_PANEL = "Verrouiller le panneau"
OPEN_APP_SETTINGS = "Paramètres de l'application"

# ── App settings dialog ────────────────────────────────────────────────
APP_SETTINGS_TITLE = "Paramètres de l'application"
APPEARANCE_LABEL = "Thème"
APPEARANCE_CHOICES = {"system": "Comme le système", "light": "Clair", "dark": "Sombre"}
SCALING_LABEL = "Taille de l'interface"
ALWAYS_ON_TOP = "Toujours au premier plan"
RESET_APP_SETTINGS = "Rétablir les valeurs par défaut"
CLOSE = "Fermer"

# ── Configuration ──────────────────────────────────────────────────────
CONFIG_SUBTITLE = "Réglages du bot. Ils s'appliquent au prochain démarrage du bot."
TOKEN_LABEL = "Token du bot"
SHOW_TOKEN = "Afficher le token"
ACTIVITY_LABEL = "Statut affiché sur Discord"
ACTIVITY_PLACEHOLDER = "Ex. : joue à Valorant"
AUTO_START = "Démarrer le bot au déverrouillage du panneau"
AUTO_RESTART = "Redémarrer automatiquement après une erreur"
TICKET_TRANSCRIPTS = "Joindre la transcription des tickets fermés au salon journal"
TICKET_TRANSCRIPTS_HINT = (
    "Demande l'intent Message Content : activez-le aussi dans le portail développeur Discord, onglet Bot."
)
VERBOSE_LOGS = "Logs détaillés : chaque événement reçu de Discord et chaque requête envoyée"
SAVE_CONFIG = "Enregistrer la configuration"
REVERT_CONFIG = "Annuler les modifications"
CLEAR_TOKEN = "Effacer le token"
CONFIG_SAVED = "Configuration enregistrée. Elle s'applique au prochain démarrage du bot."
TOKEN_FROM_ENVIRONMENT = "Token fourni par la variable DISCORD_TOKEN : il est prioritaire."
TOKEN_STORED = "Un token est enregistré dans le trousseau du système. Laissez vide pour le garder."
TOKEN_MISSING = "Aucun token enregistré. Copiez-le depuis le portail développeur Discord, onglet Bot."
TOKEN_FORMAT_WRONG = "Ce texte ne ressemble pas à un token de bot Discord (trois parties séparées par des points)."
TOKEN_CLEARED = "Token effacé du trousseau."
CLEAR_TOKEN_TITLE = "Effacer le token ?"
CLEAR_TOKEN_MESSAGE = (
    "Le token sera supprimé du trousseau du système. Pour redémarrer le bot, il faudra le coller à nouveau "
    "depuis le portail développeur Discord."
)
SAVE_FAILED = "Enregistrement impossible : {error}"
TOKEN_NOT_SAVED = "Réglages enregistrés, mais pas le token : {error}"

# ── Servers ────────────────────────────────────────────────────────────
SERVERS_SUBTITLE = "Serveurs où le bot est présent."
REFRESH_SERVERS = "Actualiser la liste"
SERVERS_OFFLINE = "Le bot n'est pas connecté. Démarrez-le pour voir ses serveurs."
GO_HOME = "Aller à l'accueil"
SERVERS_LOADING = "Chargement des serveurs…"
SERVERS_EMPTY = (
    "Le bot n'est sur aucun serveur. Ouvrez le lien d'invitation, choisissez un serveur où vous avez la permission "
    "« Gérer le serveur », puis autorisez."
)
INVITE_BOT = "Inviter le bot sur un serveur"
INVITE_OPENED = "Lien d'invitation ouvert dans le navigateur, et copié : {url}"
INVITE_COPIED = "Navigateur introuvable. Lien d'invitation copié, collez-le dans un navigateur : {url}"
SERVERS_ERROR = "Impossible de charger les serveurs : {error}"
RETRY = "Réessayer"
SERVER_DETAILS = "ID {guild_id} · {members}"
MEMBER_COUNT = "{count} membres"
MEMBER_COUNT_UNKNOWN = "membres inconnus"
LEAVE_SERVER = "Retirer le bot du serveur"
LEAVE_SERVER_TITLE = "Retirer le bot de « {name} » ?"
LEAVE_SERVER_MESSAGE = (
    "Le bot quittera le serveur « {name} ». "
    "Pour le remettre, un administrateur de ce serveur devra l'inviter à nouveau."
)
LEAVE_SERVER_CONFIRM = "Retirer le bot"
LEFT_SERVER = "Le bot a quitté le serveur « {name} »."
LEAVE_SERVER_GONE = "Le bot n'était déjà plus sur « {name} »."
LEAVE_SERVER_FAILED = "Le bot n'a pas pu quitter « {name} » : {error}"
CANCEL = "Annuler"

# ── Terminal ───────────────────────────────────────────────────────────
TERMINAL_SUBTITLE = "Journal du bot et commandes du panneau."
COMMAND_LABEL = "Commande"
COMMAND_PLACEHOLDER = "help pour la liste"
RUN_COMMAND = "Exécuter la commande"
SHOW_HELP = "Afficher l'aide"
TERMINAL_READY = "Terminal prêt. Tapez « help » pour voir les commandes."
LEVEL_PREFIX = {"warning": "Attention · ", "error": "Erreur · "}
SOURCE_LABELS = {
    "discord": "Discord ›",
    "bot": "Bot ›",
    "request": "Bot → Discord ›",
    "library": "discord.py ›",
}
SOURCE_LEGEND = (
    "Discord › ce que Discord envoie au bot   ·   Bot › ce que le bot vérifie et décide   ·   "
    "Bot → Discord › ce que le bot demande à Discord   ·   discord.py › la bibliothèque (connexion, reprises)"
)
HELP_TITLE = "Commandes disponibles :"
HELP_LINES = (
    ("help", "affiche cette aide"),
    ("status", "indique l'état du bot"),
    ("start", "démarre le bot"),
    ("stop", "arrête le bot"),
    ("sync", "republie les commandes slash sur Discord"),
    ("clear", "vide le terminal"),
)
ALREADY_RUNNING = "Le bot est déjà démarré."
ALREADY_STOPPED = "Le bot est déjà arrêté."
UNKNOWN_COMMAND = "Commande inconnue : « {command} ». Tapez « help »."
SYNC_DONE = "{count} commande(s) slash republiée(s)."
SYNC_FAILED = "Synchronisation impossible : {error}"
BOT_NOT_READY = "Le bot n'est pas connecté."

# ── Lock ───────────────────────────────────────────────────────────────
LOCK_CREATE_TITLE = "Créer le mot de passe du panneau"
LOCK_CREATE_HINT = "Premier lancement : choisissez un mot de passe pour ce panneau."
LOCK_TITLE = "Panneau verrouillé"
LOCK_HINT = "Entrez le mot de passe pour déverrouiller le panneau."
PASSWORD_LABEL = "Mot de passe"
PASSWORD_CONFIRM_LABEL = "Confirmer le mot de passe"
CREATE_PASSWORD = "Créer le mot de passe"
UNLOCK = "Déverrouiller"
CHECKING = "Vérification…"
WRONG_PASSWORD = "Mot de passe incorrect. Encore {count} essai(s) avant un blocage."
LOCKED_OUT = "Trop d'essais. Réessayez dans {seconds} s."
