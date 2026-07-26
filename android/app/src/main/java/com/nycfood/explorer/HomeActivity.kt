package com.nycfood.explorer

import android.content.Intent
import android.os.Bundle
import android.widget.Button
import androidx.appcompat.app.AppCompatActivity

class HomeActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_home)
        supportActionBar?.hide()  // full-screen landing page

        findViewById<Button>(R.id.findButton).setOnClickListener {
            startActivity(Intent(this, MainActivity::class.java))
        }

        findViewById<Button>(R.id.mapButton).setOnClickListener {
            startActivity(Intent(this, MapActivity::class.java))
        }

        fun openReport(report: String) {
            startActivity(
                Intent(this, ReportsActivity::class.java)
                    .putExtra(ReportsActivity.EXTRA_REPORT, report)
            )
        }

        findViewById<Button>(R.id.boroughReportButton).setOnClickListener {
            openReport(ReportsActivity.REPORT_BOROUGH)
        }
        findViewById<Button>(R.id.cuisineReportButton).setOnClickListener {
            openReport(ReportsActivity.REPORT_CUISINE)
        }
        findViewById<Button>(R.id.qualityReportButton).setOnClickListener {
            openReport(ReportsActivity.REPORT_QUALITY)
        }
    }
}
