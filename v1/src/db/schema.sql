-- Esquema Fase I (MVP) — ver documentation/minimal-valuable-product.md
-- Uso: mysql -u nba_user -p nba_predictions < v1/src/db/schema.sql
-- O con Docker: Get-Content v1/src/db/schema.sql | docker exec -i nba-mysql mysql -u nba_user -pPASSWORD nba_predictions

CREATE DATABASE IF NOT EXISTS nba_predictions;
USE nba_predictions;

-- 1. Información de Equipos
CREATE TABLE IF NOT EXISTS teams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nba_team_id BIGINT NULL UNIQUE COMMENT 'ID oficial NBA (URLs /stats/team/{id})',
    team_name VARCHAR(100) UNIQUE,
    abbreviation VARCHAR(10),
    conference ENUM('East', 'West')
);

-- 2. Histórico de Partidos
CREATE TABLE IF NOT EXISTS games (
    game_id VARCHAR(50) PRIMARY KEY,
    game_date DATE,
    home_team_id INT,
    away_team_id INT,
    home_score INT,
    away_score INT,
    season YEAR,
    FOREIGN KEY (home_team_id) REFERENCES teams(id),
    FOREIGN KEY (away_team_id) REFERENCES teams(id)
);

-- 3. Estadísticas Avanzadas (Box Scores)
CREATE TABLE IF NOT EXISTS game_stats (
    id INT AUTO_INCREMENT PRIMARY KEY,
    game_id VARCHAR(50),
    team_id INT,
    is_home BOOLEAN,
    pace DECIMAL(5,2),         -- Ritmo de juego
    off_rating DECIMAL(5,2),   -- Eficiencia ofensiva
    def_rating DECIMAL(5,2),   -- Eficiencia defensiva
    fg_pct DECIMAL(5,4),       -- % Tiros de campo
    three_p_pct DECIMAL(5,4),  -- % Triples
    turnovers INT,
    rebounds INT,
    FOREIGN KEY (game_id) REFERENCES games(game_id),
    FOREIGN KEY (team_id) REFERENCES teams(id),
    UNIQUE KEY uq_game_team (game_id, team_id)
);

-- 4. Predicciones guardadas (historial vs resultados en `games`)
CREATE TABLE IF NOT EXISTS prediction_records (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    game_id VARCHAR(50) NOT NULL,
    game_date DATE NOT NULL,
    season INT NOT NULL,
    home_team_id INT NOT NULL,
    away_team_id INT NOT NULL,
    predicted_home_win_prob DOUBLE NOT NULL,
    predicted_at DATETIME NOT NULL,
    model_path VARCHAR(512) NOT NULL,
    UNIQUE KEY uq_game_model (game_id, model_path(255)),
    KEY idx_game_date (game_date),
    KEY idx_predicted_at (predicted_at),
    KEY idx_season (season)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
