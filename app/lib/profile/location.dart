import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

/// A position on the map.
typedef Spot = ({double lat, double lon});

/// A fresh position with how sure the device is of it, in metres (for mission proof).
typedef Fix = ({double lat, double lon, double accuracyM});

/// Where the device is. Phones use GPS, browsers the Geolocation API (Wi-Fi based on laptops, only on
/// https or localhost) and Windows its location service. Never waited on: the map shows the student's
/// district at once and moves here when a position arrives.
abstract interface class Locator {
  factory Locator() = DeviceLocator;

  /// Asks for permission if needed, then the position; null when not allowed, off, or too slow.
  Future<Spot?> locate();

  /// A fresh, accurate position now (never the last known one, which may be from somewhere else), for
  /// the Proof Checker; null when not allowed, off, or too slow.
  Future<Fix?> fix();
}

class DeviceLocator implements Locator {
  static Future<bool> _allowed() async {
    if (!await Geolocator.isLocationServiceEnabled()) return false;
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) permission = await Geolocator.requestPermission();
    return permission != LocationPermission.denied && permission != LocationPermission.deniedForever;
  }

  @override
  Future<Fix?> fix() async {
    try {
      if (!await _allowed()) return null;
      final now = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.high, timeLimit: Duration(seconds: 10)),
      );
      return (lat: now.latitude, lon: now.longitude, accuracyM: now.accuracy);
    } catch (e) {
      debugPrint('Kaabil location: $e');
      return null;
    }
  }

  @override
  Future<Spot?> locate() async {
    try {
      if (!await _allowed()) return null;
      if (!kIsWeb) {
        // Instant on phones when the system already knows roughly where it is.
        final last = await Geolocator.getLastKnownPosition();
        if (last != null) return (lat: last.latitude, lon: last.longitude);
      }
      final now = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.medium, timeLimit: Duration(seconds: 10)),
      );
      return (lat: now.latitude, lon: now.longitude);
    } catch (e) {
      debugPrint('Kaabil location: $e');
      return null;
    }
  }
}
