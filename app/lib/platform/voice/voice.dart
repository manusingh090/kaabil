import 'dart:async';

import 'package:cross_file/cross_file.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

/// A finished recording, ready to send to the server.
class RecordedAudio {
  RecordedAudio({required this.bytes, required this.ext, required this.contentType, required this.duration});

  final Uint8List bytes;
  final String ext;
  final String contentType;
  final Duration duration;

  String get filename => 'answer.$ext';
}

/// Records the student's voice. The phone sends audio and the server sends text back (docs/ai_voice_plan.md).
class VoiceRecorder {
  final AudioRecorder _rec = AudioRecorder();
  DateTime? _startedAt;
  String _ext = 'm4a';
  String _type = 'audio/mp4';

  /// Live loudness, 0..1, for the waveform while recording.
  final ValueNotifier<double> level = ValueNotifier(0);
  StreamSubscription<Amplitude>? _amp;

  bool get isRecording => _startedAt != null;

  /// False when the person refused the microphone (or the device has none).
  Future<bool> start() async {
    if (!await _rec.hasPermission()) return false;
    var encoder = AudioEncoder.aacLc;
    _ext = 'm4a';
    _type = 'audio/mp4';
    if (kIsWeb || !await _rec.isEncoderSupported(encoder)) {
      if (await _rec.isEncoderSupported(AudioEncoder.opus)) {
        encoder = AudioEncoder.opus;
        _ext = 'webm';
        _type = 'audio/webm';
      } else {
        encoder = AudioEncoder.wav;
        _ext = 'wav';
        _type = 'audio/wav';
      }
    }
    final path = kIsWeb ? '' : '${(await getTemporaryDirectory()).path}/kaabil_${DateTime.now().millisecondsSinceEpoch}.$_ext';
    await _rec.start(RecordConfig(encoder: encoder, numChannels: 1, sampleRate: 16000), path: path);
    _startedAt = DateTime.now();
    _amp = _rec.onAmplitudeChanged(const Duration(milliseconds: 120)).listen((a) {
      // dBFS: about -45 (quiet room) to 0 (loud).
      level.value = ((a.current + 45) / 45).clamp(0.05, 1.0);
    });
    return true;
  }

  /// Null if nothing was recorded.
  Future<RecordedAudio?> stop() async {
    final started = _startedAt;
    _startedAt = null;
    await _amp?.cancel();
    level.value = 0;
    final path = await _rec.stop();
    if (path == null || started == null) return null;
    final bytes = await XFile(path).readAsBytes();
    if (bytes.isEmpty) return null;
    return RecordedAudio(bytes: bytes, ext: _ext, contentType: _type, duration: DateTime.now().difference(started));
  }

  Future<void> cancel() async {
    _startedAt = null;
    await _amp?.cancel();
    level.value = 0;
    await _rec.cancel();
  }

  void dispose() {
    _amp?.cancel();
    _rec.dispose();
    level.dispose();
  }
}

/// Reads text aloud with the phone's own voice (flutter_tts), in the student's language.
class Speaker {
  final FlutterTts _tts = FlutterTts();
  final ValueNotifier<bool> speaking = ValueNotifier(false);

  Speaker() {
    _tts.setStartHandler(() => speaking.value = true);
    _tts.setCompletionHandler(() => speaking.value = false);
    _tts.setCancelHandler(() => speaking.value = false);
    _tts.setErrorHandler((_) => speaking.value = false);
  }

  Future<void> say(String text, {required String lang}) async {
    if (text.trim().isEmpty) return;
    try {
      await _tts.stop();
      await _tts.setLanguage(lang == 'en' ? 'en-IN' : 'hi-IN');
      await _tts.setSpeechRate(kIsWeb ? 0.9 : 0.45);
      await _tts.speak(text);
    } catch (_) {
      speaking.value = false; // no voice installed: the text is still on screen
    }
  }

  Future<void> stop() async {
    try {
      await _tts.stop();
    } catch (_) {}
    speaking.value = false;
  }
}
