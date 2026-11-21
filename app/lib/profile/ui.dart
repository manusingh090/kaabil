// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

import '../app/theme.dart';
import 'app.dart';
import 'state.dart';

/// Shared pieces of the profile app, following the Kaabil UI concepts (Design direction v1):
/// cream background, blue and saffron, rounded cards, 44px+ touch targets, labels in the student's
/// language first with English underneath, status always an icon plus a word.

/// The app theme, with a Devanagari font so Hindi and Marathi match the English text.
ThemeData profileTheme() {
  final base = kaabilTheme();
  if (!useWebFonts) return base;
  final devanagari = GoogleFonts.notoSansDevanagari().fontFamily;
  return base.copyWith(textTheme: base.textTheme.apply(fontFamilyFallback: [?devanagari]));
}

/// A label in the student's language, with the English words underneath when the language is not English.
class Bi extends StatelessWidget {
  const Bi(this.en, this.hi, this.mr, {super.key, this.style, this.subStyle, this.color});

  final String en;
  final String hi;
  final String mr;
  final TextStyle? style;
  final TextStyle? subStyle;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final main = app.l(en, hi, mr);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          main,
          style: (style ?? const TextStyle(fontSize: 19, fontWeight: FontWeight.w700)).copyWith(color: color),
        ),
        if (app.lang != 'en' && en != main) // no English line when it would repeat the title
          Text(en, style: subStyle ?? TextStyle(fontSize: 14, color: color?.withValues(alpha: .85) ?? K.muted)),
      ],
    );
  }
}

/// A round 44px button with a thin border, used for back and small actions.
class RoundButton extends StatelessWidget {
  const RoundButton({super.key, required this.icon, required this.tooltip, required this.onPressed});

  final IconData icon;
  final String tooltip;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: tooltip,
    onPressed: onPressed,
    icon: Icon(icon, size: 22),
    style: IconButton.styleFrom(
      fixedSize: const Size(44, 44),
      backgroundColor: K.surface,
      foregroundColor: K.ink,
      side: const BorderSide(color: K.line),
    ),
  );
}

/// Screen header: back button, title in two languages, and an optional item on the right.
class ScreenHeader extends StatelessWidget {
  const ScreenHeader({super.key, required this.en, required this.hi, required this.mr, this.trailing, this.below});

  final String en;
  final String hi;
  final String mr;
  final Widget? trailing;
  final Widget? below;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              if (Navigator.of(context).canPop())
                RoundButton(
                  key: const Key('back'),
                  icon: Icons.arrow_back,
                  tooltip: app.l('Back', 'वापस', 'मागे'),
                  onPressed: () => Navigator.of(context).maybePop(),
                ),
              const SizedBox(width: 10),
              Expanded(
                flex: 3,
                child: Bi(
                  en,
                  hi,
                  mr,
                  style: K.display(22, height: 1.1),
                  subStyle: const TextStyle(fontSize: 13, color: K.muted),
                ),
              ),
              // Flexible so a narrow window wraps the text instead of overflowing.
              if (trailing != null)
                Flexible(
                  child: Align(alignment: Alignment.centerRight, child: trailing),
                ),
            ],
          ),
          if (below != null) ...[const SizedBox(height: 12), below!],
        ],
      ),
    );
  }
}

/// A rounded chip, peach (about you) or blue.
class Tag extends StatelessWidget {
  const Tag(this.text, {super.key, this.blue = false, this.onCard = false});

  final String text;
  final bool blue;

  /// White chip on the blue Kaabil Card.
  final bool onCard;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
    decoration: BoxDecoration(
      color: onCard ? K.surface : (blue ? K.blueTint : K.peach),
      borderRadius: BorderRadius.circular(14),
    ),
    child: Text(
      text,
      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: onCard || blue ? K.blue : K.peachDeep),
    ),
  );
}

/// A home tile: coloured icon box, two-language label, and a chevron or a small tag on the right.
class HomeTile extends StatelessWidget {
  const HomeTile({
    super.key,
    required this.icon,
    required this.tint,
    required this.ink,
    required this.title,
    required this.subtitle,
    this.onTap,
    this.tag,
  });

  final IconData icon;
  final Color tint;
  final Color ink;
  final String title;
  final String? subtitle;
  final VoidCallback? onTap;
  final String? tag;

  @override
  Widget build(BuildContext context) => Material(
    color: K.surface,
    shape: RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(20),
      side: const BorderSide(color: K.line),
    ),
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: Row(
          children: [
            Container(
              width: 56,
              height: 56,
              decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(16)),
              child: Icon(icon, size: 28, color: ink),
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
                  if (subtitle != null) Text(subtitle!, style: const TextStyle(fontSize: 14, color: K.muted)),
                ],
              ),
            ),
            if (tag != null)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                decoration: BoxDecoration(color: K.greyTint, borderRadius: BorderRadius.circular(12)),
                child: Text(
                  tag!,
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: K.grey),
                ),
              )
            else
              const Icon(Icons.chevron_right, color: K.muted),
          ],
        ),
      ),
    ),
  );
}

/// Teacher check status. Always an icon plus a word, never colour alone.
class StatusBadge extends StatelessWidget {
  const StatusBadge({super.key, required this.verified, this.onBlue = false});

  final bool verified;
  final bool onBlue;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    return Container(
      key: Key(verified ? 'badge-verified' : 'badge-waiting'),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(color: verified ? K.greenTint : K.amberTint, borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(verified ? Icons.verified : Icons.hourglass_top, size: 16, color: verified ? K.green : K.amber),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              verified
                  ? app.l('Verified by teacher', 'टीचर ने जाँचा', 'शिक्षकांनी तपासले')
                  : app.l('Waiting for teacher check', 'टीचर की जाँच बाकी', 'शिक्षकांची तपासणी बाकी'),
              style: TextStyle(fontSize: 13, color: verified ? K.greenInk : K.amberInk, fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
  }
}

/// The big saffron mic. Red while recording.
class MicButton extends StatelessWidget {
  const MicButton({super.key, required this.recording, required this.tooltip, required this.onPressed, this.size = 96});

  final bool recording;
  final String tooltip;
  final VoidCallback? onPressed;
  final double size;

  @override
  Widget build(BuildContext context) => Tooltip(
    message: tooltip,
    child: Material(
      color: onPressed == null ? K.lineStrong : (recording ? K.red : K.saffron),
      shape: CircleBorder(
        side: BorderSide(color: recording ? K.surface : K.peach, width: size / 16),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onPressed,
        child: SizedBox.square(
          dimension: size,
          child: Icon(
            recording ? Icons.stop_rounded : Icons.mic,
            size: size * .4,
            color: recording ? K.surface : K.ink,
          ),
        ),
      ),
    ),
  );
}

/// Switches between the three languages, showing the current one.
class LanguageButton extends StatelessWidget {
  const LanguageButton({super.key, required this.app});

  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final codes = languages.keys.toList();
    final next = codes[(codes.indexOf(app.lang) + 1) % codes.length];
    return Tooltip(
      message: '${languages[next]}',
      child: OutlinedButton.icon(
        key: const Key('language'),
        onPressed: () => app.setLang(next),
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(44, 44),
          padding: const EdgeInsets.symmetric(horizontal: 14),
        ),
        icon: const Icon(Icons.translate, size: 18, color: K.blue),
        label: Text(languages[app.lang]!, style: const TextStyle(fontSize: 14)),
      ),
    );
  }
}
