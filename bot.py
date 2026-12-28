import os
import asyncio
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands

DB_PATH = os.getenv("DATABASE_PATH", "rpg.sqlite3")
TOKEN = os.getenv("DISCORD_TOKEN")
TEST_GUILD_ID = os.getenv("TEST_GUILD_ID")  # Optional: faster command sync while developing

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

CHARACTER_NAME_MAX = 32


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS characters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            owner_id INTEGER NOT NULL,
            name TEXT NOT NULL COLLATE NOCASE,
            description TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT 'Unassigned',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(guild_id, owner_id, name)
        );

        CREATE TABLE IF NOT EXISTS active_characters (
            guild_id INTEGER NOT NULL,
            owner_id INTEGER NOT NULL,
            character_id INTEGER NOT NULL,
            PRIMARY KEY(guild_id, owner_id),
            FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS character_attributes (
            character_id INTEGER NOT NULL,
            attribute TEXT NOT NULL,
            rating TEXT NOT NULL,
            PRIMARY KEY(character_id, attribute),
            FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS character_skills (
            character_id INTEGER NOT NULL,
            skill TEXT NOT NULL,
            rating TEXT NOT NULL,
            PRIMARY KEY(character_id, skill),
            FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS character_professions (
            character_id INTEGER NOT NULL,
            profession TEXT NOT NULL,
            rating TEXT NOT NULL,
            PRIMARY KEY(character_id, profession),
            FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS inventory (
            character_id INTEGER NOT NULL,
            item_key TEXT NOT NULL,
            item_name TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            PRIMARY KEY(character_id, item_key),
            FOREIGN KEY(character_id) REFERENCES characters(id) ON DELETE CASCADE
        );
        """)
        await db.commit()


def current_guild_id(interaction: discord.Interaction) -> int | None:
    return interaction.guild_id


async def get_active_character(guild_id: int, owner_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT c.* FROM active_characters a
            JOIN characters c ON c.id = a.character_id
            WHERE a.guild_id = ? AND a.owner_id = ?
        """, (guild_id, owner_id))
        return await cursor.fetchone()


class CharacterGroup(app_commands.Group):
    def __init__(self):
        super().__init__(name="character", description="Create and manage your RPG characters")


character = CharacterGroup()


@character.command(name="create", description="Create a new character")
@app_commands.describe(name="Your character's name")
async def character_create(interaction: discord.Interaction, name: str):
    if interaction.guild_id is None:
        await interaction.response.send_message("Characters can only be created inside the RPG server.", ephemeral=True)
        return

    name = name.strip()
    if not name or len(name) > CHARACTER_NAME_MAX:
        await interaction.response.send_message(
            f"Character names must be between 1 and {CHARACTER_NAME_MAX} characters.", ephemeral=True
        )
        return

    async with aiosqlite.connect(DB_PATH) as db:
        try:
            cursor = await db.execute(
                "INSERT INTO characters (guild_id, owner_id, name) VALUES (?, ?, ?)",
                (interaction.guild_id, interaction.user.id, name)
            )
            character_id = cursor.lastrowid

            # Automatically select the first character created by this player.
            active = await db.execute(
                "SELECT character_id FROM active_characters WHERE guild_id = ? AND owner_id = ?",
                (interaction.guild_id, interaction.user.id)
            )
            existing = await active.fetchone()
            if existing is None:
                await db.execute("""
                    INSERT INTO active_characters (guild_id, owner_id, character_id)
                    VALUES (?, ?, ?)
                """, (interaction.guild_id, interaction.user.id, character_id))

            await db.commit()
        except aiosqlite.IntegrityError:
            await interaction.response.send_message(
                "You already have a character with that name. Choose a different name.", ephemeral=True
            )
            return

    suffix = " It is now your active character." if existing is None else " Use `/character switch` to select it."
    await interaction.response.send_message(f"Created **{discord.utils.escape_markdown(name)}**.{suffix}", ephemeral=True)


@character.command(name="list", description="List your characters in this server")
async def character_list(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT c.id, c.name, c.created_at,
                   CASE WHEN a.character_id = c.id THEN 1 ELSE 0 END AS is_active
            FROM characters c
            LEFT JOIN active_characters a
              ON a.guild_id = c.guild_id AND a.owner_id = c.owner_id
            WHERE c.guild_id = ? AND c.owner_id = ?
            ORDER BY c.created_at, c.id
        """, (interaction.guild_id, interaction.user.id))
        rows = await cursor.fetchall()

    if not rows:
        await interaction.response.send_message(
            "You don't have any characters yet. Create one with `/character create`.", ephemeral=True
        )
        return

    lines = []
    for row in rows:
        marker = " ⭐ **Active**" if row["is_active"] else ""
        lines.append(f"• **{discord.utils.escape_markdown(row['name'])}** (ID: `{row['id']}`){marker}")

    await interaction.response.send_message("**Your characters**\n" + "\n".join(lines), ephemeral=True)


@character.command(name="switch", description="Choose which of your characters is active")
@app_commands.describe(name="The exact name of the character to activate")
async def character_switch(interaction: discord.Interaction, name: str):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT id, name FROM characters
            WHERE guild_id = ? AND owner_id = ? AND name = ?
        """, (interaction.guild_id, interaction.user.id, name.strip()))
        row = await cursor.fetchone()

        if row is None:
            await interaction.response.send_message(
                "I couldn't find one of your characters with that exact name. Use `/character list` to check.", ephemeral=True
            )
            return

        await db.execute("""
            INSERT INTO active_characters (guild_id, owner_id, character_id)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, owner_id)
            DO UPDATE SET character_id = excluded.character_id
        """, (interaction.guild_id, interaction.user.id, row["id"]))
        await db.commit()

    await interaction.response.send_message(
        f"Your active character is now **{discord.utils.escape_markdown(row['name'])}**.", ephemeral=True
    )


@character.command(name="profile", description="View your active character's profile")
async def character_profile(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return

    row = await get_active_character(interaction.guild_id, interaction.user.id)
    if row is None:
        await interaction.response.send_message(
            "You don't have an active character. Create one with `/character create`.", ephemeral=True
        )
        return

    embed = discord.Embed(
        title=row["name"],
        description=row["description"] or "No character description has been added yet.",
        color=discord.Color.dark_green()
    )
    embed.add_field(name="Character ID", value=str(row["id"]), inline=True)
    embed.add_field(name="Created", value=row["created_at"], inline=True)
    embed.set_footer(text="More profile details will be added as the RPG systems are built.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@character.command(name="set-description", description="Set your active character's description")
@app_commands.describe(description="A short description of your character")
async def character_set_description(interaction: discord.Interaction, description: str):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return
    if len(description) > 1000:
        await interaction.response.send_message("Descriptions must be 1,000 characters or fewer.", ephemeral=True)
        return

    row = await get_active_character(interaction.guild_id, interaction.user.id)
    if row is None:
        await interaction.response.send_message("You don't have an active character.", ephemeral=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE characters SET description = ? WHERE id = ?", (description, row["id"]))
        await db.commit()

    await interaction.response.send_message("Your character description has been updated.", ephemeral=True)


@character.command(name="delete", description="Delete one of your characters")
@app_commands.describe(name="Exact character name", confirm="Type the character's exact name to confirm deletion")
async def character_delete(interaction: discord.Interaction, name: str, confirm: str):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return
    if name.strip() != confirm.strip():
        await interaction.response.send_message("The confirmation must exactly match the character name.", ephemeral=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT id, name FROM characters
            WHERE guild_id = ? AND owner_id = ? AND name = ?
        """, (interaction.guild_id, interaction.user.id, name.strip()))
        row = await cursor.fetchone()
        if row is None:
            await interaction.response.send_message("I couldn't find that character on your account.", ephemeral=True)
            return

        await db.execute("DELETE FROM characters WHERE id = ?", (row["id"],))
        await db.commit()

    await interaction.response.send_message(
        f"Deleted **{discord.utils.escape_markdown(row['name'])}** and its character data.", ephemeral=True
    )


@character.command(name="set-location", description="Staff: set a character's location")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(member="The character owner", character_name="Exact character name", location="New location")
async def staff_set_location(
    interaction: discord.Interaction,
    member: discord.Member,
    character_name: str,
    location: str
):
    if interaction.guild_id is None:
        await interaction.response.send_message("Use this command inside the RPG server.", ephemeral=True)
        return
    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message("You need Manage Server permission to use this command.", ephemeral=True)
        return

    # Location is stored as a profile field for this first foundation version.
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT id, description FROM characters
            WHERE guild_id = ? AND owner_id = ? AND name = ?
        """, (interaction.guild_id, member.id, character_name.strip()))
        row = await cursor.fetchone()
        if row is None:
            await interaction.response.send_message("That player doesn't own a character with that name.", ephemeral=True)
            return

        # Dedicated location column is added in the initial schema below.
        await db.execute("UPDATE characters SET location = ? WHERE id = ?", (location.strip(), row["id"]))
        await db.commit()

    await interaction.response.send_message(
        f"Set **{discord.utils.escape_markdown(character_name)}**'s location to **{discord.utils.escape_markdown(location)}**."
    )


@bot.event
async def setup_hook():
    await init_db()
    bot.tree.add_command(character)

    if TEST_GUILD_ID:
        guild = discord.Object(id=int(TEST_GUILD_ID))
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
        print(f"Synced commands to test server {TEST_GUILD_ID}.")
    else:
        await bot.tree.sync()
        print("Synced global commands. They may take a while to appear.")


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


async def main():
    if not TOKEN:
        raise RuntimeError("Set DISCORD_TOKEN in your environment or .env file.")
    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
