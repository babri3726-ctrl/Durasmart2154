import 'package:flutter/material.dart';

import '../../../core/theme.dart';
import '../stock_models.dart';

/// Excel-structured Metal & Coils tab:
/// Sections (SLIT COIL, PROFILE KANDA, GP) -> Collapsible Company Group Cards
/// with dark header subtotal + colour-coded size rows + Grand Total footer.
class MetalInventoryTab extends StatefulWidget {
  const MetalInventoryTab({
    super.key,
    required this.snapshot,
    required this.categoryFilter,
    required this.onCategoryChanged,
    required this.onRefresh,
  });

  final StockSnapshot snapshot;
  final String categoryFilter;
  final ValueChanged<String> onCategoryChanged;
  final Future<void> Function() onRefresh;

  @override
  State<MetalInventoryTab> createState() => _MetalInventoryTabState();
}

class _MetalInventoryTabState extends State<MetalInventoryTab> {
  String _searchTerm = '';
  final Set<String> _collapsedGroups = {};

  Color? _finishColorFromLabel(String label) {
    final u = label.toUpperCase();
    if (u.contains('NOVABLUE')) return const Color(0xFF1E3A8A);
    if (u.contains('BLUE')) return const Color(0xFF2563EB);
    if (u.contains('B.GREEN') || u.contains('GREEN')) {
      return const Color(0xFF15803D);
    }
    if (u.contains('RED')) return const Color(0xFFDC2626);
    if (u.contains('GREY')) return const Color(0xFF475569);
    if (u.contains('BROWN')) return const Color(0xFF78350F);
    if (u.contains('ORANGE')) return const Color(0xFFEA580C);
    if (u.contains('WHITE')) return const Color(0xFF94A3B8);
    return null;
  }

  List<MetalStockItem> _filterItems(List<MetalStockItem> items) {
    if (_searchTerm.isEmpty) return items;
    final q = _searchTerm.toLowerCase();
    return items
        .where(
          (i) =>
              i.displayTitle.toLowerCase().contains(q) ||
              i.company.toLowerCase().contains(q) ||
              i.spec.toLowerCase().contains(q),
        )
        .toList();
  }

  @override
  Widget build(BuildContext context) {
    final snap = widget.snapshot;
    final allItems = snap.allMetalItems;

    final sections = <({String key, String title, Color accent, List<MetalStockItem> items})>[
      if (widget.categoryFilter == 'ALL' || widget.categoryFilter == 'steel-coil')
        (
          key: 'steel-coil',
          title: 'SLIT COIL',
          accent: const Color(0xFF16A34A),
          items: _filterItems(snap.steelCoils),
        ),
      if (widget.categoryFilter == 'ALL' || widget.categoryFilter == 'profile-kanda')
        (
          key: 'profile-kanda',
          title: 'PROFILE KANDA',
          accent: const Color(0xFF0D9488),
          items: _filterItems(snap.profileKanda),
        ),
      if (widget.categoryFilter == 'ALL' || widget.categoryFilter == 'gp-sheet')
        (
          key: 'gp-sheet',
          title: 'GP SHEET',
          accent: const Color(0xFF2563EB),
          items: _filterItems(snap.gpSheets),
        ),
    ].where((s) => s.items.isNotEmpty).toList();

    final visibleCount = sections.fold<int>(0, (s, sec) => s + sec.items.length);
    final visibleKg = sections.fold<double>(
      0.0,
      (s, sec) => s + sec.items.fold<double>(0.0, (a, b) => a + b.quantityKg),
    );

    return Column(
      children: [
        // Section Pills + Search
        Container(
          color: Colors.white,
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
          child: Column(
            children: [
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    _catChip('ALL', 'All Metal (${allItems.length})'),
                    const SizedBox(width: 6),
                    _catChip('steel-coil', 'Slit Coil (${snap.steelCoils.length})'),
                    const SizedBox(width: 6),
                    _catChip('profile-kanda', 'Profile Kanda (${snap.profileKanda.length})'),
                    const SizedBox(width: 6),
                    _catChip('gp-sheet', 'GP (${snap.gpSheets.length})'),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                decoration: InputDecoration(
                  hintText: 'Search company or size (e.g. JSW, APL, 0.45*1250)...',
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
                    vertical: 9,
                    horizontal: 12,
                  ),
                ),
                onChanged: (v) => setState(() => _searchTerm = v),
              ),
            ],
          ),
        ),

        // Dynamic Subtotal Bar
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
                'Showing $visibleCount of ${allItems.length} items',
                style: const TextStyle(
                  fontSize: 11,
                  color: AppColors.muted,
                  fontWeight: FontWeight.w700,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  'Subtotal: ${formatStockMt(visibleKg)} (${formatStockKg(visibleKg)})',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.end,
                  style: const TextStyle(
                    fontSize: 11,
                    color: AppColors.blue,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
        ),

        // Grouped Sections
        Expanded(
          child: RefreshIndicator(
            onRefresh: widget.onRefresh,
            child: sections.isEmpty
                ? ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    children: [
                      const SizedBox(height: 60),
                      Center(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(
                              Icons.inventory_2_outlined,
                              size: 44,
                              color: AppColors.muted,
                            ),
                            const SizedBox(height: 8),
                            Text(
                              _searchTerm.isEmpty
                                  ? 'No metal snapshot available'
                                  : 'No items match "$_searchTerm"',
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
                      for (final sec in sections) ...[
                        _buildSectionBlock(sec.key, sec.title, sec.accent, sec.items),
                        const SizedBox(height: 16),
                      ],
                    ],
                  ),
          ),
        ),
      ],
    );
  }

  Widget _buildSectionBlock(
    String sectionKey,
    String title,
    Color accent,
    List<MetalStockItem> items,
  ) {
    final sectionKg = items.fold<double>(0.0, (s, e) => s + e.quantityKg);

    // Group by company (preserving order)
    final grouped = <String, List<MetalStockItem>>{};
    for (final item in items) {
      final comp = item.company.isEmpty ? 'STOCK' : item.company;
      grouped.putIfAbsent(comp, () => []).add(item);
    }

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.line),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          // Section Banner (like Excel green header: SLIT COIL / Profile Kanda / GP)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            color: accent,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 13,
                    letterSpacing: 0.4,
                  ),
                ),
                const SizedBox(width: 8),
                Flexible(
                  child: Text(
                    '${formatStockMt(sectionKg)} • ${formatStockKg(sectionKg)}',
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

          // Table Column Header (COMPANY | WEIGHT)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
            color: const Color(0xFF0F172A),
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'COMPANY / SIZE',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                    letterSpacing: 0.5,
                  ),
                ),
                Text(
                  'BAL STOCK (KG)',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w800,
                    fontSize: 10,
                    letterSpacing: 0.5,
                  ),
                ),
              ],
            ),
          ),

          // Company Groups
          for (final entry in grouped.entries)
            _buildCompanyGroup(
              groupKey: '$sectionKey::${entry.key}',
              company: entry.key,
              items: entry.value,
            ),

          // Section Grand Total Footer
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
            color: const Color(0xFF111827),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                const Text(
                  'Grand Total',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 12,
                  ),
                ),
                Text(
                  formatStockKg(sectionKg),
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCompanyGroup({
    required String groupKey,
    required String company,
    required List<MetalStockItem> items,
  }) {
    final isCollapsed = _collapsedGroups.contains(groupKey);
    final subtotalKg = items.fold<double>(0.0, (s, e) => s + e.quantityKg);

    return Column(
      children: [
        // Company Subtotal Header (like Excel dark navy Pivot row)
        InkWell(
          onTap: () => setState(() {
            if (isCollapsed) {
              _collapsedGroups.remove(groupKey);
            } else {
              _collapsedGroups.add(groupKey);
            }
          }),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
            decoration: const BoxDecoration(
              color: Color(0xFF1E3A5F),
              border: Border(top: BorderSide(color: Color(0xFF334155))),
            ),
            child: Row(
              children: [
                Icon(
                  isCollapsed
                      ? Icons.add_box_outlined
                      : Icons.indeterminate_check_box_outlined,
                  color: Colors.white70,
                  size: 16,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    company,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w800,
                      fontSize: 12,
                    ),
                  ),
                ),
                Text(
                  '${formatStockInt(subtotalKg)} kg',
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w900,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ),
        if (!isCollapsed)
          for (var i = 0; i < items.length; i++)
            _buildSizeRow(items[i], i.isOdd),
      ],
    );
  }

  Widget _buildSizeRow(MetalStockItem item, bool striped) {
    final finishColor = _finishColorFromLabel(item.displayTitle);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
        color: finishColor != null
            ? finishColor.withValues(alpha: 0.12)
            : (striped ? AppColors.background : Colors.white),
        border: const Border(top: BorderSide(color: AppColors.line)),
      ),
      child: Row(
        children: [
          if (finishColor != null) ...[
            Container(
              width: 10,
              height: 10,
              decoration: BoxDecoration(
                color: finishColor,
                borderRadius: BorderRadius.circular(3),
              ),
            ),
            const SizedBox(width: 8),
          ] else
            const SizedBox(width: 18),
          Expanded(
            child: Text(
              item.displayTitle,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
          ),
          Text(
            formatStockInt(item.quantityKg),
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w800,
              color: AppColors.ink,
            ),
          ),
        ],
      ),
    );
  }

  Widget _catChip(String key, String label) {
    final isSelected = widget.categoryFilter == key;
    return ChoiceChip(
      label: Text(label),
      selected: isSelected,
      selectedColor: AppColors.ink,
      visualDensity: VisualDensity.compact,
      labelStyle: TextStyle(
        color: isSelected ? Colors.white : AppColors.ink,
        fontWeight: isSelected ? FontWeight.bold : FontWeight.w600,
        fontSize: 11,
      ),
      onSelected: (_) => widget.onCategoryChanged(key),
    );
  }
}
