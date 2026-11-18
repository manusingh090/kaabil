import 'dart:math';

// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../app/state.dart';
import '../app/theme.dart';

/// 44 px round button with a thin border (back, listen, language).
class RoundButton extends StatelessWidget {
  const RoundButton({super.key, required this.icon, required this.onPressed, required this.tooltip, this.color = K.ink});

  final IconData icon;
  final VoidCallback? onPressed;
  final String tooltip;
  final Color color;

  @override
  Widget build(BuildContext context) => Tooltip(
    message: tooltip,
    child: Material(
      color: K.surface,
      shape: const CircleBorder(side: BorderSide(color: K.line)),
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onPressed,
        child: SizedBox(
          width: 44,
          height: 44,
          child: Icon(icon, size: 22, color: color, semanticLabel: tooltip),
        ),
      ),
    ),
  );
}

class BackCircle extends StatelessWidget {
  const BackCircle({super.key, this.fallback = '/'});

  final String fallback;

  @override
  Widget build(BuildContext context) => RoundButton(
    icon: Icons.arrow_back_rounded,
    tooltip: context.app.t('वापस', 'Back'),
    onPressed: () => context.canPop() ? context.pop() : context.go(fallback),
  );
}

/// Reads [text] aloud. Every screen has one ("voice first").
class ListenButton extends StatelessWidget {
  const ListenButton({super.key, required this.text});

  final String Function() text;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    return ValueListenableBuilder<bool>(
      valueListenable: app.speaker.speaking,
      builder: (context, speaking, _) => RoundButton(
        icon: speaking ? Icons.stop_rounded : Icons.volume_up_rounded,
        color: K.blue,
        tooltip: speaking ? app.t('रोकें', 'Stop') : app.t('यह स्क्रीन सुनें', 'Read this screen aloud'),
        onPressed: () => speaking ? app.speaker.stop() : app.say(text()),
      ),
    );
  }
}

/// Screen heading: big Baloo title, small subtitle.
class ScreenTitle extends StatelessWidget {
  const ScreenTitle({super.key, required this.title, required this.subtitle, this.size = 24});

  final String title;
  final String subtitle;
  final double size;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(title, style: K.display(size, height: 1.1)),
      if (subtitle.isNotEmpty) Text(subtitle, style: K.small),
    ],
  );
}

class KCard extends StatelessWidget {
  const KCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(14),
    this.radius = 18,
    this.color = K.surface,
    this.border = K.line,
    this.dashed = false,
    this.onTap,
  });

  final Widget child;
  final EdgeInsets padding;
  final double radius;
  final Color color;
  final Color? border;
  final bool dashed;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(radius),
      side: border == null ? BorderSide.none : BorderSide(color: border!, width: dashed ? 1.4 : 1),
    );
    return Material(
      color: color,
      shape: shape,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(padding: padding, child: child),
      ),
    );
  }
}

class Pill extends StatelessWidget {
  const Pill(this.text, {super.key, this.bg = K.blueTint, this.fg = K.blue, this.icon, this.onTap});

  final String text;
  final Color bg;
  final Color fg;
  final IconData? icon;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Material(
    color: bg,
    borderRadius: BorderRadius.circular(14),
    child: InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[Icon(icon, size: 14, color: fg), const SizedBox(width: 4)],
            Flexible(
              child: Text(
                text,
                style: TextStyle(color: fg, fontSize: 13, fontWeight: FontWeight.w600),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

/// Eligible / maybe / not now: always an icon and a word, never colour alone.
class StatusTag extends StatelessWidget {
  const StatusTag(this.result, {super.key, this.label});

  final String result;
  final String? label;

  static (IconData, Color) style(String result) => switch (result) {
    'eligible' || 'approved' || 'done' => (Icons.check_circle_rounded, K.green),
    'maybe' || 'pending' || 'waiting' => (Icons.help_rounded, K.amber),
    'rejected' => (Icons.replay_circle_filled_rounded, K.red),
    _ => (Icons.remove_circle_rounded, K.grey),
  };

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final (icon, color) = style(result);
    final text =
        label ??
        switch (result) {
          'eligible' => app.bi('मिल सकता है', 'Eligible'),
          'maybe' => app.bi('शायद', 'Maybe'),
          _ => app.bi('अभी नहीं', 'Not now'),
        };
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: 18, color: color),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            text,
            style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: color),
          ),
        ),
      ],
    );
  }
}

/// Bars like a voice note. Static (from [seed]) or live (from [level], 0..1).
class Waveform extends StatelessWidget {
  const Waveform({
    super.key,
    this.bars = 20,
    this.seed = 7,
    this.level,
    this.color = K.saffron,
    this.maxHeight = 24,
    this.width = 3,
  });

  final int bars;
  final int seed;
  final ValueNotifier<double>? level;
  final Color color;
  final double maxHeight;
  final double width;

  @override
  Widget build(BuildContext context) {
    final rnd = Random(seed);
    final shape = List.generate(bars, (_) => 0.25 + rnd.nextDouble() * 0.75);
    Widget row(double scale) => SizedBox(
      height: maxHeight,
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final h in shape)
            Container(
              margin: const EdgeInsets.symmetric(horizontal: 1.5),
              width: width,
              height: max(3, maxHeight * h * scale),
              decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(2)),
            ),
        ],
      ),
    );
    if (level == null) return row(1);
    return ValueListenableBuilder<double>(valueListenable: level!, builder: (_, v, __) => row(0.3 + 0.7 * v));
  }
}

/// The big round mic. Red while recording.
class MicButton extends StatelessWidget {
  const MicButton({
    super.key,
    required this.recording,
    required this.onTap,
    this.size = 96,
    this.idle = K.blue,
    this.ring = K.peach,
    this.iconColor = Colors.white,
    this.busy = false,
  });

  final bool recording;
  final bool busy;
  final VoidCallback? onTap;
  final double size;
  final Color idle;
  final Color ring;
  final Color iconColor;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    return Semantics(
      button: true,
      label: recording ? app.t('रिकॉर्डिंग रोकें', 'Stop recording') : app.t('बोलना शुरू करें', 'Start speaking'),
      child: GestureDetector(
        onTap: busy ? null : onTap,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 200),
          width: size,
          height: size,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: recording ? K.red : idle,
            border: Border.all(color: ring, width: size > 80 ? 6 : 4),
          ),
          alignment: Alignment.center,
          child: busy
              ? SizedBox(
                  width: size * .35,
                  height: size * .35,
                  child: CircularProgressIndicator(color: iconColor, strokeWidth: 3),
                )
              : Icon(
                  recording ? Icons.stop_rounded : Icons.mic_rounded,
                  color: recording ? Colors.white : iconColor,
                  size: size * .4,
                ),
        ),
      ),
    );
  }
}

/// "Saved on phone" line: makes offline visible.
class SavedOnPhone extends StatelessWidget {
  const SavedOnPhone({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final waiting = app.outbox.waiting.length;
    final failed = app.outbox.failed.length;
    final (icon, color, text) = failed > 0
        ? (Icons.error_rounded, K.red, app.bi('$failed नहीं भेजा जा सका', '$failed could not be sent: open settings'))
        : waiting > 0
        ? (Icons.cloud_upload_rounded, K.amber, app.bi('$waiting चीज़ें भेजनी बाकी', '$waiting waiting to sync'))
        : (Icons.check_circle_outline_rounded, K.green, app.bi('फ़ोन पर सेव है', 'Saved on phone, syncs when online'));
    return InkWell(
      onTap: () => context.push('/settings'),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          children: [
            Icon(icon, size: 16, color: color),
            const SizedBox(width: 8),
            Expanded(child: Text(text, style: K.small)),
          ],
        ),
      ),
    );
  }
}

/// Red (offline) and green (back online) wash plus pill at the top of every screen.
class NetworkBanner extends StatelessWidget {
  const NetworkBanner({super.key});

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    if (app.online && !app.backOnline) return const SizedBox.shrink();
    final offline = !app.online;
    final color = offline ? K.red : K.green;
    final wash = offline ? const Color(0xFFDC2626) : const Color(0xFF16A34A);
    return IgnorePointer(
      child: Material(
        type: MaterialType.transparency,
        child: Stack(
          children: [
            Container(
              height: 160,
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [wash.withValues(alpha: .22), wash.withValues(alpha: .08), wash.withValues(alpha: 0)],
                ),
              ),
            ),
            Align(
              alignment: Alignment.topCenter,
              child: Container(
                padding: const EdgeInsets.fromLTRB(12, 2, 12, 3),
                decoration: BoxDecoration(
                  color: color,
                  borderRadius: const BorderRadius.vertical(bottom: Radius.circular(10)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(offline ? Icons.wifi_off_rounded : Icons.check_rounded, size: 13, color: Colors.white),
                    const SizedBox(width: 6),
                    Text(
                      offline ? app.bi('ऑफ़लाइन', 'Offline, saved on phone') : app.bi('वापस ऑनलाइन', 'Back online, syncing'),
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        decoration: TextDecoration.none,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Bottom bar: Home, Path, Money, Missions.
class KBottomBar extends StatelessWidget {
  const KBottomBar({super.key, required this.location});

  final String location;

  static const tabs = ['/', '/path', '/money', '/missions'];

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final items = [
      (Icons.home_rounded, app.t('होम', 'Home')),
      (Icons.map_rounded, app.t('रास्ता', 'Path')),
      (Icons.currency_rupee_rounded, app.t('पैसा', 'Money')),
      (Icons.work_rounded, app.t('मिशन', 'Missions')),
    ];
    var current = 0;
    for (var i = 1; i < tabs.length; i++) {
      if (location.startsWith(tabs[i])) current = i;
    }
    return Container(
      decoration: const BoxDecoration(
        color: K.surface,
        border: Border(top: BorderSide(color: K.line)),
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: 68,
          child: Row(
            children: [
              for (var i = 0; i < items.length; i++)
                Expanded(
                  child: InkWell(
                    onTap: () => context.go(tabs[i]),
                    child: Semantics(
                      selected: i == current,
                      button: true,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(items[i].$1, color: i == current ? K.blue : K.muted),
                          const SizedBox(height: 2),
                          Text(
                            items[i].$2,
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: i == current ? FontWeight.w700 : FontWeight.w500,
                              color: i == current ? K.blue : K.muted,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Loads [load] and shows a spinner, then [builder], or a friendly error with retry.
class Loader<T> extends StatefulWidget {
  const Loader({super.key, required this.load, required this.builder});

  final Future<T> Function() load;
  final Widget Function(BuildContext context, T data, Future<void> Function() reload) builder;

  @override
  State<Loader<T>> createState() => _LoaderState<T>();
}

class _LoaderState<T> extends State<Loader<T>> {
  late Future<T> _future = widget.load();

  Future<void> _reload() async {
    final next = widget.load();
    setState(() => _future = next);
    try {
      await next;
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: _future,
    builder: (context, snap) {
      if (snap.connectionState != ConnectionState.done) {
        return const Center(
          child: Padding(padding: EdgeInsets.all(32), child: CircularProgressIndicator()),
        );
      }
      if (snap.hasError) return ErrorPanel(error: snap.error!, onRetry: _reload);
      return widget.builder(context, snap.data as T, _reload);
    },
  );
}

class ErrorPanel extends StatelessWidget {
  const ErrorPanel({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final network = error is ApiException && (error as ApiException).isNetwork;
    if (error is ApiException && (error as ApiException).status == 401) {
      WidgetsBinding.instance.addPostFrameCallback((_) => app.signOut());
    }
    return EmptyState(
      icon: network ? Icons.wifi_off_rounded : Icons.error_outline_rounded,
      title: network ? app.bi('इंटरनेट नहीं है', 'No connection') : app.bi('कुछ गड़बड़ हुई', 'Something went wrong'),
      body: network
          ? app.t(
              'यह पहली बार खोलने के लिए इंटरनेट चाहिए। बाद में यह फ़ोन पर सेव रहेगा।',
              'This needs the internet the first time. After that it stays saved on the phone.',
            )
          : '$error',
      action: OutlinedButton.icon(
        onPressed: onRetry,
        icon: const Icon(Icons.refresh_rounded),
        label: Text(app.bi('फिर से', 'Retry')),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, required this.body, this.action});

  final IconData icon;
  final String title;
  final String body;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 28, horizontal: 12),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 64,
          height: 64,
          decoration: const BoxDecoration(color: K.peach, shape: BoxShape.circle),
          child: Icon(icon, size: 30, color: K.peachInk),
        ),
        const SizedBox(height: 12),
        Text(
          title,
          textAlign: TextAlign.center,
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17),
        ),
        const SizedBox(height: 6),
        Text(body, textAlign: TextAlign.center, style: K.small),
        if (action != null) ...[const SizedBox(height: 14), action!],
      ],
    ),
  );
}

/// Blue full-width primary action.
class BigButton extends StatelessWidget {
  const BigButton({super.key, required this.label, required this.onPressed, this.icon, this.color = K.blue, this.busy = false});

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final Color color;
  final bool busy;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    child: FilledButton(
      style: FilledButton.styleFrom(backgroundColor: color, minimumSize: const Size.fromHeight(56)),
      onPressed: busy ? null : onPressed,
      child: busy
          ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
          : Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (icon != null) ...[Icon(icon), const SizedBox(width: 10)],
                Flexible(child: Text(label, textAlign: TextAlign.center)),
              ],
            ),
    ),
  );
}

void toast(BuildContext context, String message) =>
    ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(content: Text(message)));

/// Phone-width content column: 16 px gutters, max 520 px wide on tablets and the web.
class PhoneColumn extends StatelessWidget {
  const PhoneColumn({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.topCenter,
    child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 520), child: child),
  );
}
