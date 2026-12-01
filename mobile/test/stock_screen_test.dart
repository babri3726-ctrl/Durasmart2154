import 'package:demo_operations_mobile/core/api_sync_service.dart';
import 'package:demo_operations_mobile/data/mock_repository.dart';
import 'package:demo_operations_mobile/features/stock/stock_home_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

Widget _wrap(Widget child, MockRepository repo) =>
    ChangeNotifierProvider<MockRepository>.value(
      value: repo,
      child: MaterialApp(home: child),
    );

void main() {
  tearDown(() {
    ApiSyncService.cachedStockSummary = null;
    ApiSyncService.cachedStockUpvc = null;
  });

  testWidgets('StockHomeScreen renders restructured tabs, sync strip, and KPIs', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(411, 891);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    ApiSyncService.cachedStockSummary = {
      'snapshot': {
        'filename': '1-8-26.xlsx',
        'itemCount': 70,
        'sheetsRead': ['TOTAL STOCK', 'UPVC TOTAL STOCK', 'UPVC ITEM'],
      },
      'categories': [
        {'key': 'steel-coil', 'quantity': '1444769.000', 'figureCount': 42},
        {
          'key': 'upvc-roofing',
          'pieces': '2043',
          'footage': '24500',
          'figureCount': 28,
        },
      ],
      'materials': [
        {
          'company': 'JSW',
          'label': '0.45 x 1220mm Blue Coil',
          'categoryKey': 'steel-coil',
          'quantity': '12000.000',
        },
        {
          'company': 'APL',
          'label': 'Profile 0.50mm Red',
          'categoryKey': 'profile-kanda',
          'quantity': '3000.000',
        },
        {
          'label': 'Blue Ridge',
          'sourceLabel': 'RIDGE BLUE',
          'categoryKey': 'upvc-item',
          'quantity': '120',
        },
      ],
    };
    ApiSyncService.cachedStockUpvc = [
      {
        'colour': 'BLUE',
        'lengthFt': '12',
        'label': 'UPVC BLUE 12ft',
        'pieces': 100,
        'footage': 1200.0,
        'stockType': 'new',
      },
      {
        'colour': 'RED',
        'lengthFt': '10',
        'label': 'UPVC RED 10ft',
        'pieces': 25,
        'footage': 250.0,
        'stockType': 'waste',
      },
    ];

    await tester.pumpWidget(_wrap(const StockHomeScreen(), MockRepository()));
    await tester.pump();

    expect(find.text('Stock Inventory'), findsOneWidget);
    expect(find.text('Overview'), findsOneWidget);
    expect(find.textContaining('Metal & Coils (42)'), findsOneWidget);
    expect(find.textContaining('UPVC & Items (28)'), findsOneWidget);
    expect(find.text('1-Click Sync Now'), findsOneWidget);
    expect(find.text('Total Metal'), findsOneWidget);
    expect(find.text('UPVC Roofing'), findsOneWidget);
    await tester.drag(find.byType(ListView), const Offset(0, -300));
    await tester.pumpAndSettle();
    expect(find.text('Accessories (UPVC ITEM)'), findsOneWidget);
    expect(find.text('RIDGE'), findsOneWidget);
    expect(find.text('JHALLAR'), findsOneWidget);
    expect(find.text('CAPS'), findsOneWidget);
    expect(find.text('HIRA RIDGE'), findsOneWidget);

    // Switch to Metal & Coils tab and verify Excel-grouped sections & subtotals
    await tester.tap(find.textContaining('Metal & Coils (42)'));
    await tester.pumpAndSettle();
    expect(find.text('All Metal (2)'), findsOneWidget);
    expect(find.text('Slit Coil (1)'), findsOneWidget);
    expect(find.text('Profile Kanda (1)'), findsOneWidget);
    expect(find.text('SLIT COIL'), findsOneWidget);
    expect(find.text('JSW'), findsOneWidget);
    expect(find.textContaining('Subtotal: 15.00 MT'), findsOneWidget);

    await tester.ensureVisible(find.text('Profile Kanda (1)'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Profile Kanda (1)'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Subtotal: 3.00 MT'), findsOneWidget);

    // Switch to UPVC & Items tab and verify UPVC NEW / WASTE / ITEM matrix cards
    await tester.tap(find.textContaining('UPVC & Items (28)'));
    await tester.pumpAndSettle();
    expect(find.text('UPVC NEW'), findsOneWidget);
    expect(find.text('125 pcs (~1,450 ft)'), findsOneWidget);
    await tester.ensureVisible(find.text('UPVC Waste'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('UPVC Waste'));
    await tester.pumpAndSettle();
    expect(find.text('25 pcs (~250 ft)'), findsOneWidget);
    expect(find.text('UPVC WASTE'), findsOneWidget);
  });
}
