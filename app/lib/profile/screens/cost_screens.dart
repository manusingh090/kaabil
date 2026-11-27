import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
// Flutter 3.50 moved Material to package:material_ui; switching needs that new package, so not yet.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:kaabil_core/kaabil_core.dart';

import '../../app/theme.dart';
import '../app.dart';
import '../state.dart';

/// "₹2,000", or "₹2,000 – ₹5,000" for a range.
String inrRange(int low, int high) =>
    low == high ? formatInr(low) : '${formatInr(low)} – ${formatInr(high)}';

/// "Cost and pay" on Path details: loads `GET /careers/{id}/cost` and shows [CostView]. Hidden if the
/// server cannot be reached, so the rest of the path still shows.
class CostSection extends StatefulWidget {
  const CostSection({super.key, required this.careerId});

  final String careerId;

  @override
  State<CostSection> createState() => _CostSectionState();
}

class _CostSectionState extends State<CostSection> {
  Future<CareerCostData>? _cost;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final app = context.profileState;
    _cost ??= app.api.getCareerCost(widget.careerId, lang: app.lang);
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<CareerCostData>(
    future: _cost,
    builder: (context, snap) {
      if (snap.hasError) return const SizedBox.shrink();
      final data = snap.data;
      if (data == null) {
        return const Padding(
          padding: EdgeInsets.all(12),
          child: Center(child: CircularProgressIndicator()),
        );
      }
      return CostView(data: data);
    },
  );
}

/// Cost bar, salary range bar and payback line for one path. Every figure opens its sources on a tap.
class CostView extends StatefulWidget {
  const CostView({super.key, required this.data});

  final CareerCostData data;

  @override
  State<CostView> createState() => _CostViewState();
}

class _CostViewState extends State<CostView> {
  int _route = 0;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final data = widget.data;
    return Column(
      key: const Key('cost-section'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _heading(app.l('Cost and pay', 'ख़र्च और कमाई', 'खर्च आणि पगार')),
        if (!data.available || data.routes.isEmpty)
          Text(
            app.l(
              'No checked cost figures for this path yet.',
              'इस रास्ते के लिए अभी जाँचे हुए ख़र्च के आँकड़े नहीं हैं।',
              'या मार्गासाठी अजून तपासलेले खर्चाचे आकडे नाहीत.',
            ),
            key: const Key('cost-none'),
            style: K.small,
          )
        else ...[
          if (data.routes.length > 1)
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                for (var i = 0; i < data.routes.length; i++)
                  ChoiceChip(
                    key: Key('cost-route-${data.routes[i].routeId}'),
                    label: Text(
                      data.routes[i].label,
                      overflow: TextOverflow.ellipsis,
                    ),
                    selected: i == _route,
                    onSelected: (_) => setState(() => _route = i),
                  ),
              ],
            ),
          _RouteCostView(
            route: data.routes[math.min(_route, data.routes.length - 1)],
            data: data,
            app: app,
          ),
        ],
      ],
    );
  }
}

class _RouteCostView extends StatelessWidget {
  const _RouteCostView({
    required this.route,
    required this.data,
    required this.app,
  });

  final RouteCostData route;
  final CareerCostData data;
  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final counted = route.schemes.where((s) => s.status == 'counted').toList();
    final checking = route.schemes
        .where((s) => s.status == 'need_checking')
        .toList();
    final scholarshipSources = [for (final s in counted) ...s.sources];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 6),
        Text(
          '${app.l('Study or training', 'पढ़ाई या ट्रेनिंग', 'शिक्षण किंवा प्रशिक्षण')}: '
          '${route.months} ${app.l('months', 'महीने', 'महिने')}',
          style: K.small,
        ),
        const SizedBox(height: 8),
        _CostBars(route: route, app: app),
        _FigureRow(
          id: 'fees',
          label: app.l('Course fees', 'कोर्स फ़ीस', 'कोर्स फी'),
          part: route.fees,
          missing: route.missing.contains('fees'),
        ),
        _FigureRow(
          id: 'exams',
          label: app.l('Exam fees', 'परीक्षा फ़ीस', 'परीक्षा फी'),
          part: route.exams,
          missing: route.missing.contains('exams'),
        ),
        _FigureRow(
          id: 'materials',
          label: app.l(
            'Books and materials',
            'किताबें और सामान',
            'पुस्तके आणि साहित्य',
          ),
          part: route.materials,
          missing: route.missing.contains('materials'),
        ),
        _FigureRow(
          id: 'living',
          label: app.l(
            'Travel or hostel',
            'आना-जाना या हॉस्टल',
            'प्रवास किंवा वसतिगृह',
          ),
          part: route.living,
        ),
        _FigureRow(
          id: 'scholarships',
          label: app.l(
            'Scholarships you may get',
            'मिल सकने वाली स्कॉलरशिप',
            'मिळू शकणारी शिष्यवृत्ती',
          ),
          part: CostPartData(
            low: route.scholarships,
            high: route.scholarships,
            sources: scholarshipSources,
          ),
          minus: true,
        ),
        _FigureRow(
          id: 'stipend',
          label: app.l(
            'Stipend while training',
            'ट्रेनिंग में स्टाइपेंड',
            'प्रशिक्षणात विद्यावेतन',
          ),
          part: route.stipend,
          minus: true,
        ),
        _FigureRow(
          id: 'net',
          label: app.l('Net cost', 'कुल ख़र्च (घटाकर)', 'निव्वळ खर्च'),
          part: CostPartData(low: route.netLow, high: route.netHigh),
          strong: true,
        ),
        for (final s in counted)
          Text(
            '${s.name}: ${formatInr(s.perYear)} × ${s.years}',
            style: K.tiny,
            key: Key('scheme-${s.schemeId}'),
          ),
        if (checking.isNotEmpty) ...[
          const SizedBox(height: 6),
          Text(
            app.l(
              'Still to check (not taken off the cost):',
              'अभी जाँचना बाक़ी (ख़र्च से नहीं घटाया):',
              'अजून तपासायचे (खर्चातून वजा केले नाही):',
            ),
            style: K.small,
          ),
          for (final s in checking)
            Text(
              '${s.name}: ${formatInr(s.perYear)} × ${s.years}',
              style: K.tiny,
              key: Key('check-${s.schemeId}'),
            ),
        ],
        if (data.eligibilityCheckedAt == null)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(
              app.l(
                'Do Find money to count the scholarships you may get.',
                'आपको मिल सकने वाली स्कॉलरशिप जोड़ने के लिए Find money करें।',
                'मिळू शकणारी शिष्यवृत्ती मोजण्यासाठी Find money करा.',
              ),
              key: const Key('cost-no-check'),
              style: K.small,
            ),
          ),
        if (route.note != null)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(route.note!, style: K.tiny),
          ),
        _heading(app.l('Pay', 'कमाई', 'पगार')),
        if (data.salary == null)
          Text(
            app.l(
              'No checked pay figures yet.',
              'अभी जाँचे हुए कमाई के आँकड़े नहीं हैं।',
              'अजून तपासलेले पगाराचे आकडे नाहीत.',
            ),
            key: const Key('salary-none'),
            style: K.small,
          )
        else ...[
          _SalaryBars(salary: data.salary!, app: app),
          _FigureRow(
            id: 'salary-start',
            label: app.l(
              'At the start, a month',
              'शुरुआत में, हर महीने',
              'सुरुवातीला, दरमहा',
            ),
            part: CostPartData(
              low: data.salary!.start.low,
              high: data.salary!.start.high,
              sources: data.salary!.start.sources,
            ),
          ),
          if (data.salary!.later != null)
            _FigureRow(
              id: 'salary-later',
              label: app.l(
                'After 3 to 5 years, a month',
                '3 से 5 साल बाद, हर महीने',
                '3 ते 5 वर्षांनी, दरमहा',
              ),
              part: CostPartData(
                low: data.salary!.later!.low,
                high: data.salary!.later!.high,
                sources: data.salary!.later!.sources,
              ),
            ),
          if (data.salary!.note != null)
            Text(data.salary!.note!, style: K.tiny),
          _heading(
            app.l(
              'When it pays back',
              'ख़र्च कब वसूल होगा',
              'खर्च कधी वसूल होईल',
            ),
          ),
          _PaybackView(route: route, app: app, horizon: data.horizonMonths),
        ],
      ],
    );
  }
}

Widget _heading(String text) => Padding(
  padding: const EdgeInsets.only(top: 14, bottom: 6),
  child: Text(
    text,
    style: const TextStyle(
      fontSize: 13,
      fontWeight: FontWeight.w700,
      color: K.muted,
    ),
  ),
);

/// "official" when every source is official, else "estimate"; nothing when there is no source.
String? basisOf(List<MoneySourceData> sources) {
  if (sources.isEmpty) return null;
  return sources.every((s) => s.official) ? 'official' : 'estimate';
}

/// One figure: label, rupees, official or estimate. A tap opens its sources.
class _FigureRow extends StatelessWidget {
  const _FigureRow({
    required this.id,
    required this.label,
    required this.part,
    this.missing = false,
    this.minus = false,
    this.strong = false,
  });

  final String id;
  final String label;
  final CostPartData part;
  final bool missing;
  final bool minus;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final app = context.profileState;
    final basis = basisOf(part.sources);
    final amount = missing
        ? app.l('no figure yet', 'आँकड़ा नहीं', 'आकडा नाही')
        : '${minus && part.high > 0 ? '− ' : ''}${inrRange(part.low, part.high)}';
    final style = TextStyle(
      fontSize: 14,
      fontWeight: strong ? FontWeight.w800 : FontWeight.w500,
    );
    return InkWell(
      key: Key('cost-row-$id'),
      onTap: part.sources.isEmpty
          ? null
          : () => showSources(context, label, part),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Row(
          children: [
            Expanded(child: Text(label, style: style)),
            Text(
              amount,
              style: style.copyWith(color: missing ? K.muted : K.ink),
            ),
            if (basis != null) ...[
              const SizedBox(width: 6),
              Text(
                basis == 'official'
                    ? app.l('official', 'सरकारी', 'अधिकृत')
                    : app.l('estimate', 'अनुमान', 'अंदाज'),
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  color: basis == 'official' ? K.green : K.amber,
                ),
              ),
              const Icon(Icons.chevron_right, size: 16, color: K.muted),
            ],
          ],
        ),
      ),
    );
  }
}

/// Where a figure comes from: each source's name, link, checked date, official or estimate, and note.
Future<void> showSources(
  BuildContext context,
  String title,
  CostPartData part,
) {
  final app = context.profileState;
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (context) => SafeArea(
      child: ListView(
        key: const Key('sources-sheet'),
        shrinkWrap: true,
        padding: const EdgeInsets.all(20),
        children: [
          Text(
            title,
            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
          ),
          if (part.note != null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(part.note!, style: K.small),
            ),
          for (final s in part.sources)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    s.name,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  SelectableText(
                    s.url,
                    style: const TextStyle(fontSize: 13, color: K.blue),
                  ),
                  Text(
                    '${s.official ? app.l('Official', 'सरकारी', 'अधिकृत') : app.l('Estimate', 'अनुमान', 'अंदाज')}'
                    ' · ${app.l('checked', 'जाँचा', 'तपासले')} ${s.checked}',
                    style: K.tiny,
                  ),
                  if (s.note != null) Text(s.note!, style: K.tiny),
                ],
              ),
            ),
        ],
      ),
    ),
  );
}

Widget _bottomTitle(String text) => Padding(
  padding: const EdgeInsets.only(top: 4),
  child: Text(text, style: K.tiny, textAlign: TextAlign.center, maxLines: 2),
);

/// A bar from 0 to [low] in full colour and from [low] to [high] lighter, so a range reads at a glance.
BarChartRodData _rangeRod(int low, int high, Color color) => BarChartRodData(
  toY: high.toDouble(),
  width: 28,
  color: color.withValues(alpha: 0.35),
  borderRadius: BorderRadius.circular(4),
  rodStackItems: [BarChartRodStackItem(0, low.toDouble(), color)],
);

/// Cost, scholarships, stipend and net cost as four bars.
class _CostBars extends StatelessWidget {
  const _CostBars({required this.route, required this.app});

  final RouteCostData route;
  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final bars = [
      (app.l('Cost', 'ख़र्च', 'खर्च'), route.costLow, route.costHigh, K.blue),
      (
        app.l('Scholarships', 'स्कॉलरशिप', 'शिष्यवृत्ती'),
        route.scholarships,
        route.scholarships,
        K.green,
      ),
      (
        app.l('Stipend', 'स्टाइपेंड', 'विद्यावेतन'),
        route.stipend.low,
        route.stipend.high,
        K.saffron,
      ),
      (
        app.l('Net cost', 'कुल', 'निव्वळ'),
        route.netLow,
        route.netHigh,
        K.night,
      ),
    ];
    final top = bars.map((b) => b.$3).fold(0, math.max);
    return SizedBox(
      key: const Key('cost-bars'),
      height: 170,
      child: BarChart(
        BarChartData(
          maxY: top == 0 ? 1 : top * 1.1,
          alignment: BarChartAlignment.spaceAround,
          barTouchData: const BarTouchData(enabled: false),
          gridData: const FlGridData(show: false),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            leftTitles: const AxisTitles(),
            rightTitles: const AxisTitles(),
            topTitles: const AxisTitles(),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 34,
                getTitlesWidget: (value, meta) =>
                    _bottomTitle(bars[value.toInt()].$1),
              ),
            ),
          ),
          barGroups: [
            for (var i = 0; i < bars.length; i++)
              BarChartGroupData(
                x: i,
                barRods: [_rangeRod(bars[i].$2, bars[i].$3, bars[i].$4)],
              ),
          ],
        ),
      ),
    );
  }
}

/// Monthly pay at the start and after 3 to 5 years, each a low-to-high range.
class _SalaryBars extends StatelessWidget {
  const _SalaryBars({required this.salary, required this.app});

  final SalaryData salary;
  final ProfileState app;

  @override
  Widget build(BuildContext context) {
    final later = salary.later;
    final top = math.max(salary.start.high, later?.high ?? 0);
    final labels = [
      app.l('Start', 'शुरुआत', 'सुरुवात'),
      if (later != null) app.l('3–5 years', '3–5 साल', '3–5 वर्षे'),
    ];
    return SizedBox(
      key: const Key('salary-bars'),
      height: 150,
      child: BarChart(
        BarChartData(
          maxY: top * 1.1,
          alignment: BarChartAlignment.spaceAround,
          barTouchData: const BarTouchData(enabled: false),
          gridData: const FlGridData(show: false),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            leftTitles: const AxisTitles(),
            rightTitles: const AxisTitles(),
            topTitles: const AxisTitles(),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 24,
                getTitlesWidget: (value, meta) =>
                    _bottomTitle(labels[value.toInt()]),
              ),
            ),
          ),
          barGroups: [
            BarChartGroupData(
              x: 0,
              barRods: [
                _rangeRod(salary.start.low, salary.start.high, K.green),
              ],
            ),
            if (later != null)
              BarChartGroupData(
                x: 1,
                barRods: [_rangeRod(later.low, later.high, K.green)],
              ),
          ],
        ),
      ),
    );
  }
}

/// Spent (the net cost, flat) against earned since starting work (typical starting pay, rising each
/// month), with the month they cross marked.
class _PaybackView extends StatelessWidget {
  const _PaybackView({
    required this.route,
    required this.app,
    required this.horizon,
  });

  final RouteCostData route;
  final ProfileState app;
  final int horizon;

  String _months(int m) =>
      '$m ${m == 1 ? app.l('month', 'महीना', 'महिना') : app.l('months', 'महीने', 'महिने')}';

  @override
  Widget build(BuildContext context) {
    final typical = route.paybackTypicalPay;
    final low = route.paybackLowPay;
    if (typical == null) return const SizedBox.shrink();
    final String sentence;
    if (route.netHigh == 0) {
      sentence = app.l(
        'Nothing to pay back: stipend and scholarships cover the cost.',
        'वसूल करने को कुछ नहीं: स्टाइपेंड और स्कॉलरशिप ख़र्च पूरा करते हैं।',
        'वसूल करायला काही नाही: विद्यावेतन आणि शिष्यवृत्ती खर्च भागवतात.',
      );
    } else if (typical.month == null) {
      sentence = app.l(
        'Not within 10 years at the starting pay.',
        'शुरुआती कमाई पर 10 साल में नहीं।',
        'सुरुवातीच्या पगारावर 10 वर्षांत नाही.',
      );
    } else {
      final atLow = low?.month == null
          ? ''
          : ' (${_months(low!.month!)} ${app.l('at the lowest pay', 'सबसे कम कमाई पर', 'सर्वात कमी पगारावर')})';
      sentence =
          '${app.l('Pays back in', 'वसूल होगा', 'वसूल होईल')} ${_months(typical.month!)} '
          '${app.l('of work at typical pay', 'आम कमाई पर काम करके', 'साधारण पगारावर काम करून')}$atLow.';
    }
    final crossing = typical.month;
    final span = math.min(
      horizon,
      math.max(12, ((crossing ?? horizon) * 1.5).ceil()),
    );
    final spent = route.netHigh.toDouble();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          sentence,
          key: const Key('payback-text'),
          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 8),
        if (route.netHigh > 0)
          SizedBox(
            key: const Key('payback-line'),
            height: 170,
            child: LineChart(
              LineChartData(
                minX: 0,
                maxX: span.toDouble(),
                minY: 0,
                maxY: math.max(spent, typical.pay * span.toDouble()) * 1.05,
                lineTouchData: const LineTouchData(enabled: false),
                gridData: const FlGridData(show: false),
                borderData: FlBorderData(show: false),
                titlesData: FlTitlesData(
                  leftTitles: const AxisTitles(),
                  rightTitles: const AxisTitles(),
                  topTitles: const AxisTitles(),
                  bottomTitles: AxisTitles(
                    sideTitles: SideTitles(
                      showTitles: true,
                      reservedSize: 22,
                      interval: math.max(1, span / 4).roundToDouble(),
                      getTitlesWidget: (value, meta) =>
                          Text('${value.toInt()}', style: K.tiny),
                    ),
                  ),
                ),
                lineBarsData: [
                  LineChartBarData(
                    spots: [FlSpot(0, spent), FlSpot(span.toDouble(), spent)],
                    color: K.red,
                    barWidth: 2,
                    dotData: const FlDotData(show: false),
                  ),
                  LineChartBarData(
                    spots: [
                      const FlSpot(0, 0),
                      FlSpot(span.toDouble(), typical.pay * span.toDouble()),
                    ],
                    color: K.green,
                    barWidth: 3,
                    dotData: const FlDotData(show: false),
                  ),
                ],
                extraLinesData: ExtraLinesData(
                  verticalLines: [
                    if (crossing != null && crossing <= span)
                      VerticalLine(
                        x: crossing.toDouble(),
                        color: K.ink,
                        strokeWidth: 1,
                        dashArray: [4, 4],
                      ),
                  ],
                ),
              ),
            ),
          ),
        if (route.netHigh > 0)
          Wrap(
            spacing: 14,
            children: [
              _legend(
                K.red,
                app.l('Net cost spent', 'लगा ख़र्च', 'झालेला खर्च'),
              ),
              _legend(
                K.green,
                app.l(
                  'Earned since starting work',
                  'काम शुरू करने के बाद कमाई',
                  'काम सुरू केल्यानंतरची कमाई',
                ),
              ),
              Text(
                app.l('Months of work', 'काम के महीने', 'कामाचे महिने'),
                style: K.tiny,
              ),
            ],
          ),
      ],
    );
  }
}

Widget _legend(Color color, String text) => Row(
  mainAxisSize: MainAxisSize.min,
  children: [
    Container(width: 12, height: 3, color: color),
    const SizedBox(width: 4),
    Text(text, style: K.tiny),
  ],
);
