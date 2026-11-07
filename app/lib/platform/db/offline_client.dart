import 'dart:convert';

import 'package:crypto/crypto.dart' show sha1;
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

/// An http client that keeps the last good answer to every GET (and to the few read-only POSTs below) on the phone.
///
/// When the network is down, the saved answer is returned with the `x-kaabil-cache: 1` header, so every screen still
/// opens offline. [onNetwork] reports each request's outcome, which drives the offline / back-online banners.
class OfflineClient extends http.BaseClient {
  OfflineClient(this._prefs, {required this.onNetwork, required this.forceOffline, http.Client? inner})
    : _inner = inner ?? http.Client();

  final SharedPreferences _prefs;
  final http.Client _inner;

  /// Called with true after any response from the server and false after a network failure.
  final void Function(bool reachable) onNetwork;

  /// Demo switch: behave exactly as if the network were down.
  final bool Function() forceOffline;

  static const _prefix = 'kaabil.cache.';

  /// POSTs that only read (nothing is written on the server), so their answers are safe to replay offline.
  static const _cacheablePosts = {'/eligibility/check'};

  static String _key(http.BaseRequest req, List<int> body) {
    final digest = sha1.convert([...utf8.encode('${req.method} ${req.url}'), ...body]);
    return '$_prefix$digest';
  }

  @override
  Future<http.StreamedResponse> send(http.BaseRequest request) async {
    final cacheable = request.method == 'GET' || (request.method == 'POST' && _cacheablePosts.contains(request.url.path));
    final body = request is http.Request ? request.bodyBytes : const <int>[];
    final key = cacheable && !request.url.path.startsWith('/uploads') ? _key(request, body) : null;
    try {
      if (forceOffline()) throw http.ClientException('Offline (demo switch)', request.url);
      final res = await _inner.send(request);
      onNetwork(true);
      if (key == null || res.statusCode != 200) return res;
      final bytes = await res.stream.toBytes();
      try {
        await _prefs.setString(key, base64Encode(bytes));
      } catch (_) {
        // A full store only costs us the offline copy.
      }
      return http.StreamedResponse(Stream.value(bytes), res.statusCode, headers: res.headers, request: request);
    } on Exception {
      onNetwork(false);
      final saved = key == null ? null : _prefs.getString(key);
      if (saved == null) rethrow;
      return http.StreamedResponse(
        Stream.value(base64Decode(saved)),
        200,
        headers: {'content-type': 'application/json', 'x-kaabil-cache': '1'},
        request: request,
      );
    }
  }

  /// Forget every saved answer (on sign-out, so the next person on a shared phone sees nothing of ours).
  Future<void> clear() async {
    for (final k in _prefs.getKeys().where((k) => k.startsWith(_prefix)).toList()) {
      await _prefs.remove(k);
    }
  }
}
