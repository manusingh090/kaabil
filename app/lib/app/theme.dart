// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

/// Design tokens from the Kaabil UI concepts (docs: "Design direction v1").
/// Trust colours for money, warm tones for Kahani and Career GPS, status always paired with an icon and a word.
/// Off in widget tests (no network for font downloads); the system font is used instead.
bool useWebFonts = true;

abstract final class K {
  static const blue = Color(0xFF0B3A8F);
  static const blueDeep = Color(0xFF072A68);
  static const blueSoft = Color(0xFF164AA6);
  static const blueTint = Color(0xFFDCE8FA);
  static const bg = Color(0xFFFBF7F0);
  static const surface = Colors.white;
  static const ink = Color(0xFF1F2430);
  static const muted = Color(0xFF5B6170);
  static const line = Color(0xFFE7E1D6);
  static const lineStrong = Color(0xFFD9D2C5);
  static const track = Color(0xFFEDE6DA);
  static const saffron = Color(0xFFF2A33A);
  static const peach = Color(0xFFFDEBD3);
  static const peachInk = Color(0xFF9A5208);
  static const peachDeep = Color(0xFF7A4106);
  static const green = Color(0xFF1E7A46);
  static const greenTint = Color(0xFFE3F3E9);
  static const greenInk = Color(0xFF14532D);
  static const amber = Color(0xFF8A5A00);
  static const amberTint = Color(0xFFFDF1D8);
  static const amberInk = Color(0xFF6B4600);
  static const grey = Color(0xFF4B5160);
  static const greyTint = Color(0xFFEEEEF0);
  static const red = Color(0xFFB42318);
  static const night = Color(0xFF1F2430);
  static const nightCard = Color(0xFF2C3240);
  static const nightMuted = Color(0xFFC9CEDA);
  static const nightLine = Color(0xFFE1E4EB);

  /// Headline face (Baloo 2), with Devanagari fallback.
  static TextStyle display(double size, {Color color = ink, FontWeight weight = FontWeight.w700, double height = 1.15}) {
    final style = TextStyle(fontSize: size, fontWeight: weight, color: color, height: height);
    return useWebFonts ? GoogleFonts.baloo2(textStyle: style) : style;
  }

  static const body = TextStyle(fontSize: 15, color: ink);
  static const small = TextStyle(fontSize: 13, color: muted);
  static const tiny = TextStyle(fontSize: 12, color: muted);
}

ThemeData kaabilTheme() {
  final base = ThemeData(
    useMaterial3: true,
    fontFamily: useWebFonts ? GoogleFonts.notoSans().fontFamily : null,
    colorScheme: ColorScheme.fromSeed(seedColor: K.blue, primary: K.blue, surface: K.bg),
    scaffoldBackgroundColor: K.bg,
  );
  final text = base.textTheme.apply(bodyColor: K.ink, displayColor: K.ink);
  return base.copyWith(
    textTheme: text,
    dividerColor: K.line,
    snackBarTheme: const SnackBarThemeData(behavior: SnackBarBehavior.floating),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: K.surface,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: K.lineStrong),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: K.lineStrong),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: K.blue, width: 2),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(44, 52),
        shape: const StadiumBorder(),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(44, 44),
        shape: const StadiumBorder(),
        side: const BorderSide(color: K.lineStrong),
        foregroundColor: K.ink,
        backgroundColor: K.surface,
        textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
      ),
    ),
  );
}
