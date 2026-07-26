package com.nycfood.explorer

import android.os.Bundle
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class StatsActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_stats)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)
        val text = findViewById<TextView>(R.id.statsText)

        lifecycleScope.launch {
            try {
                val segments = withContext(Dispatchers.IO) { Api.service.outdoorComparison() }
                val violations = withContext(Dispatchers.IO) { Api.service.criticalViolations() }

                val sb = StringBuilder()
                sb.append("OUTDOOR DINING vs HYGIENE\n")
                sb.append("(integration of the two data sources)\n\n")
                for (s in segments) {
                    sb.append("${s.segment}\n")
                    sb.append("  restaurants: ${s.restaurants}\n")
                    sb.append("  avg latest score: ${s.avgLatestScore} (lower = cleaner)\n")
                    sb.append("  grade A rate: ${s.pctGradeA}%\n\n")
                }
                sb.append("\nTOP CRITICAL VIOLATIONS CITY-WIDE\n\n")
                for ((i, v) in violations.withIndex()) {
                    sb.append("${i + 1}. [${v.code}] ${v.description}\n")
                    sb.append("    ${v.occurrences} occurrences in ${v.restaurantsAffected} restaurants\n\n")
                }
                text.text = sb.toString()
            } catch (e: Exception) {
                Toast.makeText(this@StatsActivity,
                    "Failed to load: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()  // return to the search screen
        return true
    }
}
