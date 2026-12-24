-- Users table: Track Discord users with custom nicknames/titles
CREATE TABLE IF NOT EXISTS users (
    discord_id BIGINT PRIMARY KEY,
    display_name TEXT NOT NULL,
    custom_nickname TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Conversations table: Store conversation history for context
CREATE TABLE IF NOT EXISTS conversations (
    id BIGSERIAL PRIMARY KEY,
    discord_id BIGINT NOT NULL REFERENCES users(discord_id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Index for faster queries on conversations
CREATE INDEX IF NOT EXISTS idx_conversations_discord_id_created_at 
ON conversations(discord_id, created_at DESC);

-- Index for cleanup queries (finding old conversations)
CREATE INDEX IF NOT EXISTS idx_conversations_created_at
ON conversations(created_at);

-- Guild commands table: Commands and features turned on or off per server
-- Anything without a row uses its default
CREATE TABLE IF NOT EXISTS guild_commands (
    guild_id BIGINT NOT NULL,
    command_name TEXT NOT NULL,
    enabled BOOLEAN NOT NULL,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (guild_id, command_name)
);

-- Deadlock channels table: The channel each server's Deadlock post-game stats go to
CREATE TABLE IF NOT EXISTS deadlock_channels (
    guild_id BIGINT PRIMARY KEY,
    channel_id BIGINT NOT NULL,
    role_id BIGINT NOT NULL,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Deadlock players table: Discord users linked to a Steam account in a server
-- enabled is the opt-in for post-game posts. Only games that started after
-- enabled_at and have a higher match ID than last_match_id get posted
CREATE TABLE IF NOT EXISTS deadlock_players (
    guild_id BIGINT NOT NULL,
    discord_id BIGINT NOT NULL,
    account_id BIGINT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    enabled_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_match_id BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, discord_id)
);
