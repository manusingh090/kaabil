import 'package:flutter/foundation.dart';
import 'package:just_audio/just_audio.dart';

/// Plays Kaabil's spoken reply from the server's short-lived audio link.
abstract interface class ReplyPlayer {
  factory ReplyPlayer() = _JustAudioPlayer;

  /// Call from the student's tap, before waiting for the reply. Browsers only let a page play sound
  /// soon after a tap; the reply arrives 10 to 30 seconds later, so the player is started here
  /// (with a moment of silence) and is then allowed to play the reply.
  void unlock();

  /// Plays [url]. Returns false if the browser or phone would not play it (the text is always on screen).
  Future<bool> play(String url);

  Future<void> stop();

  Future<void> dispose();
}

class _JustAudioPlayer implements ReplyPlayer {
  final AudioPlayer _player = AudioPlayer();

  /// Plays only the silence. Using the reply player for it made the browser play the last reply again
  /// from the start, because that player still held the last reply.
  final AudioPlayer _unlocker = AudioPlayer();

  @override
  void unlock() {
    // A new tap: the last reply stops and is not heard again.
    _player.stop().catchError((Object e) => debugPrint('Kaabil audio: stop failed: $e'));
    // Not awaited: play() must start inside the tap. It finishes when the silence ends.
    _unlocker
        .pause()
        .then((_) => _unlocker.setAudioSource(AudioSource.uri(Uri.dataFromBytes(_silence, mimeType: 'audio/wav'))))
        .then((_) => _unlocker.play())
        .catchError((Object e) => debugPrint('Kaabil audio: unlock failed: $e'));
  }

  @override
  Future<bool> play(String url) async {
    try {
      await _player.stop();
      await _player.setUrl(url);
      // play() completes only when the clip ends, but fails at once if the browser blocks it.
      return await Future.any([
        _player.play().then((_) => true),
        Future<bool>.delayed(const Duration(milliseconds: 1500), () => true),
      ]);
    } catch (e) {
      debugPrint('Kaabil audio: could not play the reply: $e');
      return false;
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _player.stop();
    } catch (_) {}
  }

  @override
  Future<void> dispose() async {
    await _unlocker.dispose();
    await _player.dispose();
  }
}

/// A tenth of a second of silence as a WAV file (8 kHz, mono, 16-bit).
final Uint8List _silence = () {
  const samples = 800;
  const dataBytes = samples * 2;
  final b = ByteData(44 + dataBytes);
  void text(int at, String s) {
    for (var i = 0; i < s.length; i++) {
      b.setUint8(at + i, s.codeUnitAt(i));
    }
  }

  text(0, 'RIFF');
  b.setUint32(4, 36 + dataBytes, Endian.little);
  text(8, 'WAVE');
  text(12, 'fmt ');
  b.setUint32(16, 16, Endian.little); // header size
  b.setUint16(20, 1, Endian.little); // PCM
  b.setUint16(22, 1, Endian.little); // mono
  b.setUint32(24, 8000, Endian.little); // sample rate
  b.setUint32(28, 16000, Endian.little); // bytes per second
  b.setUint16(32, 2, Endian.little); // bytes per sample
  b.setUint16(34, 16, Endian.little); // bits per sample
  text(36, 'data');
  b.setUint32(40, dataBytes, Endian.little);
  return b.buffer.asUint8List();
}();
