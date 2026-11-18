// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../platform/sync/outbox.dart';
import '../../ui/widgets.dart';
import 'fact_questions.dart';

class _HaqData {
  _HaqData(this.check, this.applied);

  final EligibilityCheck check;
  final Set<String> applied;
}

/// Haq: scholarships and schemes the student can claim. Rules decide, the app only explains.
/// A "maybe" asks exactly one question (the rules engine's ask_fact); the answer re-runs the rules.
class HaqScreen extends StatelessWidget {
  const HaqScreen({super.key});

  static Future<_HaqData> _load(KaabilApi api) async {
    final check = await api.checkSchemes();
    var applied = <String>{};
    try {
      applied = {
        for (final a in await api.myApplications())
          if (a.targetType == 'scheme') a.targetId,
      };
    } on ApiException catch (_) {}
    return _HaqData(check, applied);
  }

  @override
  Widget build(BuildContext context) => SafeArea(
    child: PhoneColumn(
      child: Loader<_HaqData>(
        load: () => _load(context.api),
        builder: (context, data, reload) => _HaqBody(initial: data, reload: reload),
      ),
    ),
  );
}

class _HaqBody extends StatefulWidget {
  const _HaqBody({required this.initial, required this.reload});

  final _HaqData initial;
  final Future<void> Function() reload;

  @override
  State<_HaqBody> createState() => _HaqBodyState();
}

class _HaqBodyState extends State<_HaqBody> {
  late EligibilityCheck _check = widget.initial.check;
  late final Set<String> _applied = {...widget.initial.applied};

  /// Answers given on this screen (also saved to the profile through the outbox).
  final Json _answers = {};

  /// Scheme id -> (fact answered, result before). Shows "now eligible" / "not this one" with a change button.
  final Map<String, (String, String)> _changed = {};
  bool _busy = false;
  bool _showNo = false;

  Future<void> _answer(SchemeResult scheme, String fact, Object? value) async {
    final app = context.appRead;
    setState(() => _busy = true);
    final before = {for (final r in _check.results) r.schemeId: r.result};
    if (value == null) {
      _answers.remove(fact);
      _changed.removeWhere((_, v) => v.$1 == fact);
    } else {
      _answers[fact] = value;
    }
    await app.saveFacts({fact: value});
    try {
      final next = await app.api.checkSchemes(_answers);
      setState(() {
        _check = next;
        if (value != null) {
          for (final r in next.results) {
            if (r.schemeId == scheme.schemeId || (before[r.schemeId] == 'maybe' && r.result != 'maybe')) {
              _changed[r.schemeId] = (fact, before[r.schemeId] ?? 'maybe');
            }
          }
        }
      });
    } on ApiException catch (e) {
      if (mounted) {
        toast(
          context,
          e.isNetwork
              ? app.t('जवाब फ़ोन पर सेव है, ऑनलाइन होने पर जाँचेंगे', 'Answer saved on phone; we will check when online')
              : e.message,
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _apply(SchemeResult s) async {
    final app = context.appRead;
    if (s.applyUrl.isNotEmpty) await launchUrl(Uri.parse(s.applyUrl), mode: LaunchMode.externalApplication);
    if (_applied.contains(s.schemeId)) return;
    try {
      await app.api.apply('scheme', s.schemeId);
    } on ApiException catch (e) {
      if (e.isNetwork) {
        await app.queue(_applicationJob(s));
      } else if (e.status != 409) {
        if (mounted) toast(context, e.message);
        return;
      }
    }
    setState(() => _applied.add(s.schemeId));
  }

  OutboxJob _applicationJob(SchemeResult s) => OutboxJob(
    id: newUuid(),
    kind: 'event',
    data: {
      'type': 'application.created',
      'payload': {'target_type': 'scheme', 'target_id': s.schemeId},
      'title': s.name,
    },
    createdAt: DateTime.now(),
  );

  void _why(SchemeResult s) {
    final app = context.appRead;
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: .6,
        builder: (context, scroll) => ListView(
          controller: scroll,
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
          children: [
            Text(s.name, style: K.display(22)),
            const SizedBox(height: 6),
            StatusTag(s.result),
            const SizedBox(height: 14),
            Text(app.bi('नियम', 'Rules'), style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            for (final r in s.reasons)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      switch (r.result) {
                        'true' => Icons.check_circle_rounded,
                        'false' => Icons.cancel_rounded,
                        _ => Icons.help_rounded,
                      },
                      size: 18,
                      color: switch (r.result) {
                        'true' => K.green,
                        'false' => K.grey,
                        _ => K.amber,
                      },
                    ),
                    const SizedBox(width: 8),
                    Expanded(child: Text(r.text, style: const TextStyle(fontSize: 14))),
                  ],
                ),
              ),
            if (s.documents.isNotEmpty) ...[
              const SizedBox(height: 14),
              Text(app.bi('ज़रूरी कागज़', 'Documents'), style: const TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              for (final d in s.documents)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 2),
                  child: Row(
                    children: [
                      const Icon(Icons.description_outlined, size: 18, color: K.muted),
                      const SizedBox(width: 8),
                      Expanded(child: Text(d)),
                    ],
                  ),
                ),
            ],
            if (s.deadline != null) ...[
              const SizedBox(height: 14),
              Text(
                '${app.t('आखिरी तारीख', 'Deadline')}: ${formatDate(s.deadline)}',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            ],
            const SizedBox(height: 14),
            if (s.sourceUrl.isNotEmpty)
              OutlinedButton.icon(
                onPressed: () => launchUrl(Uri.parse(s.sourceUrl), mode: LaunchMode.externalApplication),
                icon: const Icon(Icons.account_balance_rounded),
                label: Text(app.bi('सरकारी स्रोत', 'Official source')),
              ),
            const SizedBox(height: 8),
            Text(app.t('नियम तय करते हैं, AI सिर्फ़ समझाता है।', 'Rules decide, AI only explains.'), style: K.tiny),
          ],
        ),
      ),
    );
  }

  String _say(AppState app) {
    final e = _check.withResult('eligible').toList();
    final m = _check.withResult('maybe').length;
    final total = e.fold<int>(0, (s, r) => s + r.benefitInr);
    return app.t(
      '${e.length} योजनाएँ मिल सकती हैं, कुल ${formatInr(total)} साल का। $m में एक सवाल बाकी है।',
      '${e.length} schemes you can get, ${formatInr(total)} a year in all. $m need one more answer.',
    );
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final eligible = _check.withResult('eligible').toList();
    final maybe = _check.withResult('maybe').toList();
    final no = _check.withResult('no').toList();
    final changedCards = _check.results.where((r) => _changed.containsKey(r.schemeId) && r.result != 'maybe').toList();

    return RefreshIndicator(
      onRefresh: widget.reload,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 20),
        children: [
          Row(
            children: [
              Expanded(
                child: ScreenTitle(
                  title: app.t('पैसा ढूँढो · Haq', 'Find money · Haq'),
                  subtitle: app.t('स्कॉलरशिप और योजनाएँ जो तुम ले सकते हो', 'Scholarships and schemes you can claim'),
                ),
              ),
              ListenButton(text: () => _say(app)),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              _Count(n: eligible.length, label: app.t('मिल सकता है', 'Eligible'), bg: K.greenTint, fg: K.green, sub: K.greenInk),
              const SizedBox(width: 8),
              _Count(n: maybe.length, label: app.bi('शायद', 'Maybe'), bg: K.amberTint, fg: K.amber, sub: K.amberInk),
              const SizedBox(width: 8),
              _Count(n: no.length, label: app.t('अभी नहीं', 'Not now'), bg: K.greyTint, fg: K.grey, sub: K.grey),
            ],
          ),
          if (_check.results.isEmpty)
            EmptyState(
              icon: Icons.savings_rounded,
              title: app.bi('अभी कोई योजना नहीं', 'No schemes yet'),
              body: app.t(
                'सर्वर पर योजनाएँ जुड़ते ही यहाँ दिखेंगी।',
                'Schemes will show here once they are added on the server.',
              ),
            ),
          for (final s in eligible.where((s) => !_changed.containsKey(s.schemeId))) ...[
            const SizedBox(height: 12),
            _EligibleCard(s: s, applied: _applied.contains(s.schemeId), onApply: () => _apply(s), onWhy: () => _why(s)),
          ],
          for (final s in changedCards) ...[
            const SizedBox(height: 12),
            _ChangedCard(
              s: s,
              busy: _busy,
              onChange: () => _answer(s, _changed[s.schemeId]!.$1, null),
              onApply: s.result == 'eligible' ? () => _apply(s) : null,
              applied: _applied.contains(s.schemeId),
              onWhy: () => _why(s),
            ),
          ],
          for (final s in maybe) ...[
            const SizedBox(height: 12),
            _MaybeCard(s: s, busy: _busy, onAnswer: (fact, v) => _answer(s, fact, v), onWhy: () => _why(s)),
          ],
          if (no.isNotEmpty) ...[
            const SizedBox(height: 12),
            Material(
              color: K.greyTint,
              borderRadius: BorderRadius.circular(16),
              child: InkWell(
                borderRadius: BorderRadius.circular(16),
                onTap: () => setState(() => _showNo = !_showNo),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  child: Row(
                    children: [
                      const Icon(Icons.remove_circle_rounded, color: K.grey),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          app.t('${no.length} योजनाएँ अभी नहीं · क्यों देखें', '${no.length} not for now · see why'),
                          style: const TextStyle(fontSize: 14),
                        ),
                      ),
                      Icon(_showNo ? Icons.expand_less_rounded : Icons.expand_more_rounded, color: K.grey),
                    ],
                  ),
                ),
              ),
            ),
            if (_showNo)
              for (final s in no.where((s) => !_changed.containsKey(s.schemeId)))
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: KCard(
                    onTap: () => _why(s),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(s.name, style: const TextStyle(fontWeight: FontWeight.w600)),
                              Text(s.reasons.where((r) => r.result == 'false').map((r) => r.text).join(' · '), style: K.small),
                            ],
                          ),
                        ),
                        const Icon(Icons.chevron_right_rounded, color: K.muted),
                      ],
                    ),
                  ),
                ),
          ],
          const SizedBox(height: 18),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Icon(Icons.gavel_rounded, size: 16, color: K.muted),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  app.t(
                    'नियम तय करते हैं, AI सिर्फ़ समझाता है। हर नतीजा सरकारी स्रोत से जुड़ा है। · Rules decide, AI explains.',
                    'Rules decide, AI explains. Every result links to an official source.',
                  ),
                  style: K.tiny,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Count extends StatelessWidget {
  const _Count({required this.n, required this.label, required this.bg, required this.fg, required this.sub});

  final int n;
  final String label;
  final Color bg;
  final Color fg;
  final Color sub;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(14)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$n',
            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 20, color: fg),
          ),
          Text(
            label,
            style: TextStyle(fontSize: 12, color: sub),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    ),
  );
}

/// White card with a 4 px colour strip on top (the design's status cards).
class _StripCard extends StatelessWidget {
  const _StripCard({required this.strip, required this.child});

  final Color strip;
  final Widget child;

  @override
  Widget build(BuildContext context) => Container(
    decoration: BoxDecoration(
      color: K.surface,
      borderRadius: BorderRadius.circular(18),
      border: Border.all(color: K.line),
    ),
    clipBehavior: Clip.antiAlias,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(height: 4, color: strip),
        Padding(padding: const EdgeInsets.fromLTRB(14, 10, 14, 14), child: child),
      ],
    ),
  );
}

class _Benefit extends StatelessWidget {
  const _Benefit(this.amount);

  final int amount;

  @override
  Widget build(BuildContext context) => Text.rich(
    TextSpan(
      children: [
        TextSpan(
          text: formatInr(amount),
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 18),
        ),
        TextSpan(text: context.app.t('/साल', '/yr'), style: K.tiny),
      ],
    ),
  );
}

class _EligibleCard extends StatelessWidget {
  const _EligibleCard({required this.s, required this.applied, required this.onApply, required this.onWhy});

  final SchemeResult s;
  final bool applied;
  final VoidCallback onApply;
  final VoidCallback onWhy;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final days = daysUntil(s.deadline);
    return _StripCard(
      strip: K.green,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(child: StatusTag('eligible')),
              _Benefit(s.benefitInr),
            ],
          ),
          const SizedBox(height: 6),
          Text(s.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          if (s.documents.isNotEmpty) Text('${app.t('कागज़', 'Papers')}: ${s.documents.join(', ')}', style: K.small),
          if (days != null && days >= 0)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                app.t('$days दिन बाकी · ${formatDate(s.deadline)}', '$days days left · ${formatDate(s.deadline)}'),
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: days <= 14 ? K.red : K.amber),
              ),
            ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: applied ? K.greenInk : K.green,
                    minimumSize: const Size.fromHeight(44),
                  ),
                  onPressed: onApply,
                  icon: Icon(applied ? Icons.check_rounded : Icons.open_in_new_rounded, size: 18),
                  label: Text(applied ? app.bi('आवेदन शुरू', 'Applied') : app.bi('आवेदन करें', 'Apply')),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton(onPressed: onWhy, child: Text(app.bi('क्यों?', 'Why'))),
            ],
          ),
        ],
      ),
    );
  }
}

class _MaybeCard extends StatefulWidget {
  const _MaybeCard({required this.s, required this.busy, required this.onAnswer, required this.onWhy});

  final SchemeResult s;
  final bool busy;
  final void Function(String fact, Object value) onAnswer;
  final VoidCallback onWhy;

  @override
  State<_MaybeCard> createState() => _MaybeCardState();
}

class _MaybeCardState extends State<_MaybeCard> {
  bool _recording = false;
  bool _hearing = false;

  String get _fact => widget.s.askFact ?? (widget.s.missingFacts.isEmpty ? '' : widget.s.missingFacts.first);

  Future<void> _typed(FactQuestion q) async {
    final app = context.appRead;
    final ctrl = TextEditingController();
    final text = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(app.t(q.hi, q.en)),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          keyboardType: q.numeric ? TextInputType.number : TextInputType.text,
          decoration: InputDecoration(hintText: q.numeric ? '₹' : ''),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: Text(app.t('रहने दें', 'Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, ctrl.text), child: Text(app.t('ठीक', 'OK'))),
        ],
      ),
    );
    if (text != null && text.trim().isNotEmpty) widget.onAnswer(_fact, parseTyped(text));
  }

  /// Voice answer: transcribe, then match it to an option (or a number).
  Future<void> _voice(FactQuestion q) async {
    final app = context.appRead;
    if (_recording) {
      setState(() {
        _recording = false;
        _hearing = true;
      });
      final audio = await app.recorder.stop();
      try {
        if (audio == null) return;
        final text = (await app.api.transcribe(audio.bytes, lang: app.lang, filename: audio.filename)).toLowerCase();
        final match = q.options.where((o) => text.contains(o.hi.toLowerCase()) || text.contains(o.en.toLowerCase())).firstOrNull;
        if (match != null) {
          widget.onAnswer(_fact, match.value);
        } else if (q.numeric && RegExp(r'\d').hasMatch(text)) {
          widget.onAnswer(_fact, parseTyped(text.replaceAll(RegExp(r'[^0-9]'), '')));
        } else if (mounted) {
          toast(context, app.t('सुना: "$text". बटन दबाकर चुनो।', 'Heard: "$text". Please tap an option.'));
        }
      } on ApiException catch (_) {
        if (mounted) toast(context, app.t('आवाज़ अभी नहीं समझ पाए', 'Voice not available right now'));
      } finally {
        if (mounted) setState(() => _hearing = false);
      }
      return;
    }
    if (await app.recorder.start()) {
      setState(() => _recording = true);
      app.say(app.t(q.hi, q.en));
    }
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final q = questionFor(_fact);
    return _StripCard(
      strip: const Color(0xFFD99A1E),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: StatusTag('maybe', label: app.bi('शायद', 'One question left'))),
              if (widget.s.benefitInr > 0) _Benefit(widget.s.benefitInr),
            ],
          ),
          const SizedBox(height: 6),
          Text(widget.s.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          const SizedBox(height: 8),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(color: K.amberTint, borderRadius: BorderRadius.circular(12)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(app.t(q.hi, q.en), style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                Text(app.t(q.en, q.hi), style: const TextStyle(fontSize: 12, color: K.amberInk)),
                if (q.why != null) ...[
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      const Icon(Icons.lock_rounded, size: 13, color: K.amberInk),
                      const SizedBox(width: 4),
                      Expanded(
                        child: Text(app.t(q.why!.$1, q.why!.$2), style: const TextStyle(fontSize: 11, color: K.amberInk)),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final o in q.options)
                OutlinedButton(
                  onPressed: widget.busy ? null : () => widget.onAnswer(_fact, o.value),
                  child: Text(app.t(o.hi, o.en)),
                ),
              if (q.numeric)
                OutlinedButton.icon(
                  onPressed: widget.busy ? null : () => _typed(q),
                  icon: const Icon(Icons.keyboard_rounded, size: 18),
                  label: Text(app.t('लिखें', 'Type')),
                ),
              MicButton(
                recording: _recording,
                busy: _hearing,
                onTap: widget.busy ? null : () => _voice(q),
                size: 44,
                ring: K.amberTint,
              ),
            ],
          ),
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(onPressed: widget.onWhy, child: Text(app.bi('क्यों?', 'Why'))),
          ),
        ],
      ),
    );
  }
}

class _ChangedCard extends StatelessWidget {
  const _ChangedCard({
    required this.s,
    required this.busy,
    required this.onChange,
    required this.onApply,
    required this.applied,
    required this.onWhy,
  });

  final SchemeResult s;
  final bool busy;
  final VoidCallback onChange;
  final VoidCallback? onApply;
  final bool applied;
  final VoidCallback onWhy;

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final yes = s.result == 'eligible';
    final failed = s.reasons.where((r) => r.result == 'false').map((r) => r.text).join(' · ');
    return _StripCard(
      strip: yes ? K.green : const Color(0xFF8A8F9C),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: StatusTag(
                  s.result,
                  label: yes ? app.bi('अब मिल सकता है', 'Now eligible') : app.bi('अभी नहीं', 'Not this one'),
                ),
              ),
              OutlinedButton(
                onPressed: busy ? null : onChange,
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size(0, 36),
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                ),
                child: Text(app.t('बदलें', 'Change')),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(s.name, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          Text(
            yes
                ? app.t('आपके जवाब से नियम पूरा हुआ · Your answer completed the rule.', 'Your answer completed the rule.')
                : (failed.isEmpty ? app.t('दूसरे विकल्प नीचे हैं।', 'Other options are below.') : failed),
            style: K.small,
          ),
          if (yes && onApply != null) ...[
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: K.green, minimumSize: const Size.fromHeight(44)),
                    onPressed: onApply,
                    icon: Icon(applied ? Icons.check_rounded : Icons.open_in_new_rounded, size: 18),
                    label: Text(applied ? app.bi('आवेदन शुरू', 'Applied') : app.bi('आवेदन करें', 'Apply')),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton(onPressed: onWhy, child: Text(app.bi('क्यों?', 'Why'))),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
