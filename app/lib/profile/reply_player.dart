import 'package:just_audio/just_audio.dart';

/// Plays Kaabil's spoken reply from the server's short-lived audio link.
abstract interface class ReplyPlayer {
  factory ReplyPlayer() = _JustAudioPlayer;

  /// Plays [url]; does nothing on failure (the reply text is always on screen).
  Future<void> play(String url);

  Future<void> stop();

  Future<void> dispose();
}

class _JustAudioPlayer implements ReplyPlayer {
  final AudioPlayer _player = AudioPlayer();

  @override
  Future<void> play(String url) async {
    try {
      await _player.stop();
      await _player.setUrl(url);
      await _player.play();
    } catch (_) {}
  }

  @override
  Future<void> stop() async {
    try {
      await _player.stop();
    } catch (_) {}
  }

  @override
  Future<void> dispose() => _player.dispose();
}
