// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../../app/state.dart';
import '../../app/theme.dart';
import '../../ui/widgets.dart';

class _WalletData {
  _WalletData(this.wallet, this.credentials, this.pending);

  final Wallet wallet;
  final List<Credential> credentials;
  final int pending;
}

/// Wallet: what the student earned (learning credits for under-18s, money for adults), recent payments,
/// and the signed credentials their teacher approved.
class WalletScreen extends StatelessWidget {
  const WalletScreen({super.key});

  static Future<_WalletData> _load(KaabilApi api) async {
    final wallet = await api.wallet();
    var creds = <Credential>[];
    var pending = 0;
    try {
      creds = await api.myCredentials();
    } on ApiException catch (_) {}
    try {
      pending = (await api.myAttempts()).where((a) => a.teacherStatus == 'pending').length;
    } on ApiException catch (_) {}
    return _WalletData(wallet, creds, pending);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: PhoneColumn(
        child: Loader<_WalletData>(
          load: () => _load(context.api),
          builder: (context, d, reload) => _WalletBody(data: d, reload: reload),
        ),
      ),
    ),
  );
}

class _WalletBody extends StatefulWidget {
  const _WalletBody({required this.data, required this.reload});

  final _WalletData data;
  final Future<void> Function() reload;

  @override
  State<_WalletBody> createState() => _WalletBodyState();
}

class _WalletBodyState extends State<_WalletBody> {
  bool _paying = false;

  Future<void> _withdraw(Wallet w) async {
    final app = context.appRead;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(app.bi('UPI में भेजें?', 'Withdraw to UPI?')),
        content: Text(
          app.t(
            '${formatInr(w.payableInr)} तुम्हारे UPI खाते में जाएँगे।',
            '${formatInr(w.payableInr)} will go to your UPI account.',
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: Text(app.t('रहने दें', 'Cancel'))),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(app.t('भेजें', 'Send'))),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _paying = true);
    try {
      await app.api.payout(w.payableInr);
      if (mounted) toast(context, app.t('भेज दिया!', 'Sent!'));
      await widget.reload();
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _paying = false);
    }
  }

  void _showQr(Credential c) {
    final app = context.appRead;
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(c.skillName),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            SizedBox(
              width: 220,
              height: 220,
              child: QrImageView(data: c.verifyUrl, padding: EdgeInsets.zero),
            ),
            const SizedBox(height: 12),
            Text(
              app.t('कोई भी यह QR स्कैन करके जाँच सकता है कि यह असली है।', 'Anyone can scan this to check it is genuine.'),
              textAlign: TextAlign.center,
              style: K.small,
            ),
            const SizedBox(height: 6),
            SelectableText(c.verifyUrl, style: K.tiny, textAlign: TextAlign.center),
          ],
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: Text(app.t('बंद करें', 'Close')))],
      ),
    );
  }

  String _entryTitle(AppState app, WalletEntry e) {
    if (e.note.isNotEmpty) return e.note;
    return switch (e.kind) {
      'credit' => app.t('सीखने के क्रेडिट', 'Learning credits'),
      'payout' => app.t('UPI में भेजा', 'Sent to UPI'),
      _ => app.t('मिशन की कमाई', 'Mission earning'),
    };
  }

  @override
  Widget build(BuildContext context) {
    final app = context.app;
    final w = widget.data.wallet;
    final recent = [...w.entries]..sort((a, b) => (b.createdAt ?? DateTime(0)).compareTo(a.createdAt ?? DateTime(0)));
    return RefreshIndicator(
      onRefresh: widget.reload,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
        children: [
          Row(
            children: [
              const BackCircle(fallback: '/missions'),
              const SizedBox(width: 10),
              Expanded(child: Text(app.t('मेरा बटुआ · Wallet', 'My wallet · बटुआ'), style: K.display(24, height: 1.1))),
            ],
          ),
          const SizedBox(height: 14),
          KCard(
            radius: 22,
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(app.bi('कुल कमाई', 'Total earned'), style: K.small),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Text(formatInr(w.totalInr), style: K.display(44, height: 1)),
                    const SizedBox(width: 12),
                    ListenButton(
                      text: () =>
                          app.t('तुमने कुल ${formatInr(w.totalInr)} कमाए।', 'You have earned ${formatInr(w.totalInr)} in all.'),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                if (w.isMinor)
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(color: K.blueTint, borderRadius: BorderRadius.circular(14)),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(Icons.school_rounded, color: K.blue),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            app.t(
                              '18 से कम उम्र में कमाई सीखने के क्रेडिट बनती है: कोर्स और किताबों के लिए। 18 के बाद UPI में ले सकते हो।',
                              'Under 18, earnings become learning credits for courses and books. From 18 you can withdraw to UPI.',
                            ),
                            style: const TextStyle(fontSize: 13, color: K.blue),
                          ),
                        ),
                      ],
                    ),
                  )
                else
                  BigButton(
                    label: w.payableInr > 0
                        ? app.bi('UPI में भेजें ${formatInr(w.payableInr)}', 'Withdraw ${formatInr(w.payableInr)} to UPI')
                        : app.bi('सब भेज दिया', 'All withdrawn'),
                    busy: _paying,
                    onPressed: w.payableInr > 0 ? () => _withdraw(w) : null,
                  ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Text(app.bi('हाल के भुगतान', 'Recent'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
          const SizedBox(height: 6),
          if (recent.isEmpty)
            Text(
              app.t('पहला मिशन पूरा करो, कमाई यहाँ दिखेगी।', 'Finish your first mission and earnings show here.'),
              style: K.small,
            ),
          for (final e in recent.take(10))
            Container(
              padding: const EdgeInsets.symmetric(vertical: 10),
              decoration: const BoxDecoration(
                border: Border(bottom: BorderSide(color: K.line)),
              ),
              child: Row(
                children: [
                  Container(
                    width: 40,
                    height: 40,
                    decoration: BoxDecoration(color: e.kind == 'payout' ? K.blueTint : K.greenTint, shape: BoxShape.circle),
                    child: Icon(
                      e.kind == 'payout' ? Icons.north_east_rounded : Icons.check_rounded,
                      color: e.kind == 'payout' ? K.blue : K.green,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(_entryTitle(app, e), style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                        Text(
                          '${e.kind == 'payout' ? app.t('UPI', 'UPI') : app.t('शिक्षक ने मंज़ूर किया', 'Approved by teacher')} · ${formatDate(e.createdAt)}',
                          style: K.tiny,
                        ),
                      ],
                    ),
                  ),
                  Text(
                    e.kind == 'payout' ? '-${formatInr(e.amountInr)}' : '+${formatInr(e.amountInr)}',
                    style: TextStyle(fontWeight: FontWeight.w700, color: e.kind == 'payout' ? K.ink : K.green),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 18),
          Text(app.bi('मेरे प्रमाणपत्र', 'My credentials'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
          const SizedBox(height: 10),
          for (final c in widget.data.credentials) ...[
            KCard(
              child: Row(
                children: [
                  Container(
                    width: 48,
                    height: 48,
                    decoration: BoxDecoration(color: K.blueTint, borderRadius: BorderRadius.circular(14)),
                    child: const Icon(Icons.workspace_premium_rounded, color: K.blue),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(c.skillName, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
                        Text(
                          '${app.t('जाँचा गया', 'Verified')}${c.issuer.isEmpty ? '' : ' · ${c.issuer}'} · ${formatDate(c.issuedAt)}',
                          style: K.tiny,
                        ),
                      ],
                    ),
                  ),
                  OutlinedButton(
                    onPressed: () => _showQr(c),
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 40),
                      foregroundColor: K.blue,
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                    ),
                    child: Text(app.t('QR दिखाएँ', 'Show QR')),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
          ],
          if (widget.data.pending > 0)
            KCard(
              dashed: true,
              border: K.lineStrong,
              child: Row(
                children: [
                  Container(
                    width: 48,
                    height: 48,
                    decoration: BoxDecoration(color: K.greyTint, borderRadius: BorderRadius.circular(14)),
                    child: const Icon(Icons.lock_clock_rounded, color: K.grey),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      app.t(
                        '${widget.data.pending} मिशन जाँच में · मंज़ूरी पर प्रमाणपत्र मिलेगा',
                        '${widget.data.pending} missions being checked · credential on approval',
                      ),
                      style: const TextStyle(fontSize: 14),
                    ),
                  ),
                ],
              ),
            ),
          if (widget.data.credentials.isEmpty && widget.data.pending == 0)
            Text(
              app.t(
                'मिशन पूरे करो, शिक्षक की मंज़ूरी पर प्रमाणपत्र मिलेगा।',
                'Finish missions; each teacher approval can earn a credential.',
              ),
              style: K.small,
            ),
        ],
      ),
    );
  }
}
