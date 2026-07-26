package com.nycfood.explorer

import android.annotation.SuppressLint
import android.os.Bundle
import android.webkit.WebView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import com.google.gson.Gson
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * NYC map with one marker per restaurant, colored by its current grade
 * (latest graded inspection). Rendered with Leaflet + OpenStreetMap in
 * a WebView, so no Google Maps API key is needed. The data comes from
 * the Flask API (/restaurants/map) via Retrofit and is embedded into
 * the page as JSON.
 */
class MapActivity : AppCompatActivity() {

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_map)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        val web = findViewById<WebView>(R.id.mapWebView)
        web.settings.javaScriptEnabled = true

        lifecycleScope.launch {
            try {
                val points = withContext(Dispatchers.IO) { Api.service.mapPoints() }
                // Gson escapes <, > etc., so restaurant names are HTML-safe
                web.loadDataWithBaseURL(
                    "https://localhost/", buildHtml(Gson().toJson(points)),
                    "text/html", "utf-8", null
                )
            } catch (e: Exception) {
                Toast.makeText(this@MapActivity,
                    "Failed to load map data: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()  // return to the home page
        return true
    }

    private fun buildHtml(pointsJson: String) = """
        <!DOCTYPE html>
        <html>
        <head>
          <meta name="viewport" content="width=device-width, initial-scale=1.0">
          <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
          <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
          <style>
            html, body, #map { height: 100%; margin: 0; }
            .legend {
              background: white; padding: 8px 12px; border-radius: 6px;
              font: 13px sans-serif; box-shadow: 0 1px 4px rgba(0,0,0,.3);
            }
            .legend i {
              display: inline-block; width: 11px; height: 11px;
              border-radius: 50%; margin-right: 6px;
            }
          </style>
        </head>
        <body>
        <div id="map"></div>
        <script>
          var points = $pointsJson;

          var map = L.map('map').setView([40.7128, -74.0060], 11);
          L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19,
            attribution: '&copy; OpenStreetMap contributors'
          }).addTo(map);

          function gradeColor(g) {
            if (g === 'A') return '#2E7D32';   // green  = best
            if (g === 'B') return '#F9A825';   // amber
            if (g === 'C') return '#C62828';   // red    = worst
            return '#757575';                  // P/Z/N  = pending/other
          }

          points.forEach(function (p) {
            L.circleMarker([p.latitude, p.longitude], {
              radius: 6, weight: 1, color: '#ffffff',
              fillColor: gradeColor(p.grade), fillOpacity: 0.85
            }).addTo(map).bindPopup(
              '<b>' + p.dba + '</b><br>' +
              'Grade: ' + (p.grade || 'ungraded') +
              ' &middot; Score: ' + (p.score == null ? 'n/a' : p.score) +
              '<br><small>lower score = cleaner</small>'
            );
          });

          var legend = L.control({position: 'bottomright'});
          legend.onAdd = function () {
            var div = L.DomUtil.create('div', 'legend');
            div.innerHTML =
              '<i style="background:#2E7D32"></i>Grade A<br>' +
              '<i style="background:#F9A825"></i>Grade B<br>' +
              '<i style="background:#C62828"></i>Grade C<br>' +
              '<i style="background:#757575"></i>Pending / other';
            return div;
          };
          legend.addTo(map);
        </script>
        </body>
        </html>
    """.trimIndent()
}
