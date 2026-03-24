-- Historial de predicciones vs resultados (JOIN con games cuando exista marcador)
USE nba_predictions;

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
