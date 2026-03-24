-- Evita duplicados al re-ejecutar el scraper de game_stats
USE nba_predictions;

ALTER TABLE game_stats
  ADD UNIQUE KEY uq_game_team (game_id, team_id);
