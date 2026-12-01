import 'package:flutter/material.dart';

import '../../../core/theme.dart';
import '../stock_models.dart';

/// Excel-structured UPVC & Items tab:
/// Sections: UPVC NEW, UPVC OLD, UPVC WASTE (each with colour-grouped
/// Feet | Total matrix cards + Grand Total), plus UPVC ITEM (RIDGE, JHALLAR,
/// CAPS, HIRA RIDGE) colour matrix cards.
class UpvcInventoryTab extends StatefulWidget {
  const UpvcInventoryTab({
    super.key,
    required this.snapshot,
    required this.onRefresh,
  });

  final StockSnapshot snapshot;
  final Future<void> Function() onRefresh;

  @override
  State<UpvcInventoryTab> createState() => _UpvcInventoryTabState();
}

class _UpvcInventoryTabState extends State<UpvcInventoryTab> {
  String _selectedSection = 'ALL'; // ALL, new, old, waste, items
  String _selectedColor = 'ALL';
  String _lengthQuery = '';

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;
    const colors = ['ALL', 'BLUE', 'RED', 'BROWN', 'GREEN', 'WHITE', 'GREY'];

    final filteredUpvc = snap.upvcRows.where((r) {
      if (_selectedSection == 'items') return false;
      if (_selectedSection != 'ALL' && r.stockType != _selectedSection) {
        return false;
      }
      if (_selectedColor != 'ALL' && r.colour != _selectedColor) {
        return false;
      }
      if (_lengthQuery.isNotEmpty) {
        final q = _lengthQuery.toLowerCase();
        return r.lengthFt.toLowerCase().contains(q) ||
            r.label.toLowerCase().contains(q);
      }
      return true;
    }).toList();

    final newRows = filteredUpvc.where((r) => r.stockType == 'new').toList();
    final oldRows = filteredUpvc.where((r) => r.stockType == 'old').toList();
    final wasteRows =
        filteredUpvc.where((r) => r.stockType == 'waste').toList();

    final showItems =
        (_selectedSection == 'ALL' || _selectedSection == 'items') &&
            snap.accessories.isNotEmpty;

    final filteredPcs = filteredUpvc.fold<int>(0, (s, r) => s + r.pieces);
    final filteredFt = filteredUpvc.fold<double>(0.0, (s, r) => s + r.footage);

    return Column(
      children: [
        // Section & Colour Filters
        Container(
          color: Colors.white,
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
          child: Column(
            children: [
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    _sectionChip('ALL', 'All'),
                    const SizedBox(width: 6),
                    _sectionChip('new', 'UPVC New'),
                    const SizedBox(width: 6),
                    _sectionChip('old', 'UPVC Old'),
                    const SizedBox(width: 6),
                    _sectionChip('waste', 'UPVC Waste'),
                    const SizedBox(width: 6),
                    _sectionChip('items', 'UPVC Items'),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: colors.map((c) {
                    final isSel = _selectedColor == c;
                    final swatch =
                        c == 'ALL' ? AppColors.ink : upvcSwatchColor(c);
                    return Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: ChoiceChip(
                        avatar: c == 'ALL'
                            ? null
                            : Container(
                                width: 10,
                                height: 10,
                                decoration: BoxDecoration(
                                  color: swatch,
                                  shape: BoxShape.circle,
                                  border: Border.all(
                                    color: Colors.white,
                                    width: 1,
                                  ),
                                ),
                              ),
                        label: Text(c == 'ALL' ? 'All Colours' : c),
                        selected: isSel,
                        selectedColor: swatch,
                        visualDensity: VisualDensity.compact,
                        labelStyle: TextStyle(
                          color: isSel ? Colors.white : AppColors.ink,
                          fontWeight: FontWeight.w700,
                          fontSize: 10,
                        ),
                        onSelected: (_) => setState(() => _selectedColor = c),
                      ),
                    );
                  }).toList(),
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                decoration: InputDecoration(
                  hintText: 'Filter by feet (e.g. 8, 12, 16, 20)...',
                  hintStyle: const TextStyle(fontSize: 12),
                  prefixIcon: const Icon(Icons.search_rounded, size: 18),
                  filled: true,
                  fillColor: AppColors.background,
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(10),
                    borderSide: const BorderSide(color: AppColors.line),
                  ),
                  enabledBorder: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(10),
                    borderSide: const BorderSide(color: AppColors.line),
                  ),
                  isDense: true,
                  contentPadding: const EdgeInsets.symmetric(
                    vertical: 8,
                    horizontal: 12,
                  ),
                ),
                onChanged: (v) => setState(() => _lengthQuery = v),
              ),
            ],
          ),
        ),

        // Dynamic Filtered Subtotal Bar
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          decoration: const BoxDecoration(
            color: AppColors.background,
            border: Border(bottom: BorderSide(color: AppColors.line)),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                _selectedSection == 'items'
                    ? '${snap.accessories.length} accessory rows'
                    : 'Showing ${filteredUpvc.length} of ${snap.upvcRows.isNotEmpty ? snap.upvcRows.length : snap.upvcItemCount} rows',
                style: const TextStyle(
                  fontSize: 11,
                  color: AppColors.muted,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  _selectedSection == 'items'
                      ? '${formatStockInt(snap.totalAccessoryPieces)} pcs'
                      : '${formatStockInt(filteredPcs)} pcs (~${formatStockInt(filteredFt)} ft)',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.end,
                  style: const TextStyle(
                    fontSize: 11,
                    color: AppColors.green,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
        ),

        // Matrix Content
        Expanded(
          child: RefreshIndicator(
            onRefresh: widget.onRefresh,
            child: (filteredUpvc.isEmpty && !showItems)
                ? ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    children: [
                      const SizedBox(height: 60),
                      Center(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(
                              Icons.roofing_rounded,
                              size: 44,
                              color: AppColors.muted,
                            ),
                            const SizedBox(height: 8),
                            Text(
                              _selectedColor == 'ALL'
                                  ? 'No UPVC snapshot available'
                                  : 'No UPVC items for $_selectedColor',
                              style: const TextStyle(color: AppColors.muted),
                            ),
                          ],
                        ),
                      ),
                    ],
                  )
                : ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
                    children: [
                      if (newRows.isNotEmpty) ...[
                        _buildUpvcSection(
                          title: 'UPVC NEW',
                          bannerColor: const Color(0xFF15803D),
                          rows: newRows,
                        ),
                        const SizedBox(height: 16),
                      ],
                      if (oldRows.isNotEmpty) ...[
                        _buildUpvcSection(
                          title: 'UPVC OLD',
                          bannerColor: const Color(0xFFD97706),
                          rows: oldRows,
                        ),
                        const SizedBox(height: 16),
                      ],
                      if (wasteRows.isNotEmpty) ...[
                        _buildUpvcSection(
                          title: 'UPVC WASTE',
                          bannerColor: const Color(0xFFDC2626),
                          rows: wasteRows,
                        ),
                        const SizedBox(height: 16),
                      ],
                      if (showItems) _buildAccessoriesSection(snap),
                    ],
                  ),
          ),
        ),
      ],
    );
  }

  Widget _buildUpvcSection({
    required String title,
    required Color bannerColor,
    required List<UpvcStockRow> rows,
  }) {
    final totalPcs = rows.fold<int>(0, (s, r) => s + r.pieces);
    final totalFt = rows.fold<double>(0.0, (s, r) => s + r.footage);

    // Group by colour
    final byColor = <String, List<UpvcStockRow>>{};
    for (final r in rows) {
      byColor.putIfAbsent(r.colour, () => []).add(r);
    }
    for (final list in byColor.values) {
      list.sort((a, b) => a.numericLengthFt.compareTo(b.numericLengthFt));
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // Gold/Section Banner matching Excel "UPVC NEW / UPVC OLD / UPVC WASTE"
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: bannerColor,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                title,
                style: const TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w900,
                  fontSize: 14,
                  letterSpacing: 0.6,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  '${formatStockInt(totalPcs)} pcs • ${formatStockInt(totalFt)} ft',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.end,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 12,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),

        // 2-Column Colour Matrix Cards (matching Excel side-by-side colour tables)
        _buildTwoColumnGrid(
          byColor.entries
              .map(
                (e) => _UpvcColourMatrixCard(
                  colour: e.key,
                  rows: e.value,
                ),
              )
              .toList(),
        ),
      ],
    );
  }

  Widget _buildAccessoriesSection(StockSnapshot snap) {
    final groups = ['RIDGE', 'JHALLAR', 'CAPS', 'HIRA RIDGE'];
    final cards = <Widget>[];
    for (final grp in groups) {
      final items = snap.accessories
          .where((a) => a.group == grp)
          .where((a) =>
              _selectedColor == 'ALL' ||
              a.label.toUpperCase().contains(_selectedColor))
          .toList();
      if (items.isNotEmpty) {
        cards.add(_AccessoryMatrixCard(groupName: grp, items: items));
      }
    }
    if (cards.isEmpty) return const SizedBox.shrink();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            color: const Color(0xFF0F766E),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'UPVC ITEM (ACCESSORIES)',
                style: TextStyle(
                  color: Colors.white,
                  fontWeight: FontWeight.w900,
                  fontSize: 13,
                  letterSpacing: 0.5,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  '${formatStockInt(snap.totalAccessoryPieces)} pcs',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.end,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 12,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),
        _buildTwoColumnGrid(cards),
      ],
    );
  }

  Widget _buildTwoColumnGrid(List<Widget> cards) {
    final rows = <Widget>[];
    for (var i = 0; i < cards.length; i += 2) {
      rows.add(
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: cards[i]),
              const SizedBox(width: 10),
              if (i + 1 < cards.length)
                Expanded(child: cards[i + 1])
              else
                const Expanded(child: SizedBox.shrink()),
            ],
          ),
        ),
      );
    }
    return Column(children: rows);
  }

  Widget _sectionChip(String key, String label) {
    final isSelected = _selectedSection == key;
    return ChoiceChip(
      label: Text(label),
      selected: isSelected,
      selectedColor: AppColors.ink,
      visualDensity: VisualDensity.compact,
      labelStyle: TextStyle(
        color: isSelected ? Colors.white : AppColors.ink,
        fontWeight: FontWeight.w700,
        fontSize: 10,
      ),
      onSelected: (_) => setState(() => _selectedSection = key),
    );
  }
}

class _UpvcColourMatrixCard extends StatelessWidget {
  const _UpvcColourMatrixCard({
    required this.colour,
    required this.rows,
  });

  final String colour;
  final List<UpvcStockRow> rows;

  @override
  Widget build(BuildContext context) {
    final swatch = upvcSwatchColor(colour);
    final totalPcs = rows.fold<int>(0, (s, r) => s + r.pieces);

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          // Header: Colour | Feet | Total (matching Excel black header)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            color: const Color(0xFF0F172A),
            child: Row(
              children: [
                Expanded(
                  flex: 3,
                  child: Text(
                    colour,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w900,
                      fontSize: 11,
                    ),
                  ),
                ),
                const Expanded(
                  flex: 2,
                  child: Text(
                    'Feet',
                    textAlign: TextAlign.right,
                    style: TextStyle(
                      color: Colors.white70,
                      fontWeight: FontWeight.w700,
                      fontSize: 10,
                    ),
                  ),
                ),
                const Expanded(
                  flex: 2,
                  child: Text(
                    'Total',
                    textAlign: TextAlign.right,
                    style: TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize: 10,
                    ),
                  ),
                ),
              ],
            ),
          ),

          // Rows
          for (var i = 0; i < rows.length; i++)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: swatch.withValues(alpha: i.isEven ? 0.14 : 0.07),
                border: const Border(top: BorderSide(color: AppColors.line)),
              ),
              child: Row(
                children: [
                  Expanded(
                    flex: 3,
                    child: Text(
                      '$colour ${i + 1}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 10,
                        fontWeight: FontWeight.w700,
                        color: swatch == const Color(0xFF94A3B8)
                            ? AppColors.ink
                            : swatch,
                      ),
                    ),
                  ),
                  Expanded(
                    flex: 2,
                    child: Text(
                      rows[i].lengthFt,
                      textAlign: TextAlign.right,
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                        color: AppColors.ink,
                      ),
                    ),
                  ),
                  Expanded(
                    flex: 2,
                    child: Text(
                      formatStockInt(rows[i].pieces),
                      textAlign: TextAlign.right,
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w800,
                        color: AppColors.ink,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // Grand Total Footer
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            color: const Color(0xFF0F172A),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Grand Total',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                  ),
                ),
                Text(
                  formatStockInt(totalPcs),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _AccessoryMatrixCard extends StatelessWidget {
  const _AccessoryMatrixCard({
    required this.groupName,
    required this.items,
  });

  final String groupName;
  final List<AccessoryItem> items;

  @override
  Widget build(BuildContext context) {
    final totalPcs = items.fold<int>(0, (s, e) => s + e.pieces);

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            color: const Color(0xFF0F172A),
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Colour',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                  ),
                ),
                Text(
                  'Total',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                  ),
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            color: const Color(0xFF1E3A5F),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  groupName,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 11,
                  ),
                ),
                Text(
                  formatStockInt(totalPcs),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          for (var i = 0; i < items.length; i++)
            Builder(
              builder: (context) {
                final colorName = items[i]
                    .label
                    .replaceAll(RegExp(groupName, caseSensitive: false), '')
                    .trim();
                final swatch = upvcSwatchColor(
                  colorName.isEmpty ? items[i].label : colorName,
                );
                return Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 6,
                  ),
                  decoration: BoxDecoration(
                    color: swatch.withValues(alpha: i.isEven ? 0.14 : 0.08),
                    border: const Border(top: BorderSide(color: AppColors.line)),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Flexible(
                        child: Text(
                          colorName.isEmpty ? items[i].label : colorName,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 10,
                            fontWeight: FontWeight.w700,
                            color: AppColors.ink,
                          ),
                        ),
                      ),
                      Text(
                        formatStockInt(items[i].pieces),
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: AppColors.ink,
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            color: const Color(0xFF0F172A),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Grand Total',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                  ),
                ),
                Text(
                  formatStockInt(totalPcs),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
