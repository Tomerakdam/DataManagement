package com.nycfood.explorer

import android.content.res.ColorStateList
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * The three read-only reports that the CLI exposes as options 3, 4 and 7.
 * Which one is shown is decided by the "report" intent extra, so all three
 * share one layout and one adapter.
 */
class ReportsActivity : AppCompatActivity() {

    companion object {
        const val EXTRA_REPORT = "report"
        const val REPORT_BOROUGH = "borough"
        const val REPORT_CUISINE = "cuisine"
        const val REPORT_QUALITY = "quality"
    }

    private val adapter = ReportAdapter()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_reports)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        val titleText = findViewById<TextView>(R.id.reportTitle)
        val subtitleText = findViewById<TextView>(R.id.reportSubtitle)
        val boroPicker = findViewById<Spinner>(R.id.boroPicker)
        val list = findViewById<RecyclerView>(R.id.reportList)
        list.layoutManager = LinearLayoutManager(this)
        list.adapter = adapter

        when (intent.getStringExtra(EXTRA_REPORT)) {
            REPORT_BOROUGH -> {
                title = "Worst in borough"
                titleText.text = "Dirtiest restaurants"
                subtitleText.text =
                    "Highest average inspection score, at least 2 inspections (higher = worse)"
                boroPicker.visibility = View.VISIBLE
                boroPicker.adapter = ArrayAdapter.createFromResource(
                    this, R.array.boro_report_options,
                    android.R.layout.simple_spinner_dropdown_item)
                boroPicker.onItemSelectedListener =
                    object : AdapterView.OnItemSelectedListener {
                        override fun onItemSelected(
                            parent: AdapterView<*>?, view: View?, position: Int, id: Long
                        ) = loadBorough(parent?.getItemAtPosition(position).toString())

                        override fun onNothingSelected(parent: AdapterView<*>?) = Unit
                    }
            }
            REPORT_CUISINE -> {
                title = "Grades by cuisine"
                titleText.text = "Grade distribution by cuisine"
                subtitleText.text = "Cuisines with at least 10 graded inspections"
                loadCuisines()
            }
            REPORT_QUALITY -> {
                title = "Data quality"
                titleText.text = "Data-quality dashboard"
                subtitleText.text = "Missing values and entity-resolution match audit"
                loadQuality()
            }
        }
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()  // return to the home page
        return true
    }

    private fun loadBorough(boro: String) = load {
        Api.service.worstInBorough(boro).map { r ->
            ReportRow(
                title = r.dba,
                subtitle = listOfNotNull(r.cuisine, "${r.inspections} inspections")
                    .joinToString(" · "),
                badge = r.avgScore.toString(),
                badgeColor = scoreColor(r.avgScore)
            )
        }
    }

    private fun loadCuisines() = load {
        Api.service.cuisineGrades().map { c ->
            ReportRow(
                title = c.cuisine,
                subtitle = "A: ${c.a}   B: ${c.b}   C: ${c.c}",
                badge = "${c.pctA}%",
                badgeColor = when {
                    c.pctA >= 90 -> GREEN
                    c.pctA >= 70 -> AMBER
                    else -> RED
                }
            )
        }
    }

    private fun loadQuality() = load {
        val dq = Api.service.dataQuality()
        val rows = mutableListOf(ReportRow(header = "Missing values"))
        for (m in dq.missingValues) {
            val pct = if (m.total == 0) 0.0
                      else Math.round(1000.0 * m.missing / m.total) / 10.0
            rows += ReportRow(
                title = m.fieldName,
                subtitle = "${m.missing} missing of ${m.total} rows",
                badge = "$pct%",
                badgeColor = if (pct >= 25) AMBER else GREEN
            )
        }
        rows += ReportRow(header = "Entity-resolution match audit")
        for (a in dq.matchAudit) {
            rows += ReportRow(
                title = a.matchMethod,
                subtitle = "${a.links} links to outdoor-dining applications",
                badge = a.avgSimilarity.toString(),
                badgeColor = if (a.avgSimilarity >= 0.95) GREEN else AMBER
            )
        }
        rows
    }

    /** Runs a report query off the main thread and shows the rows. */
    private fun load(query: suspend () -> List<ReportRow>) {
        lifecycleScope.launch {
            try {
                val rows = withContext(Dispatchers.IO) { query() }
                adapter.submit(rows)
                if (rows.isEmpty()) toast("No results")
            } catch (e: Exception) {
                toast("Failed to load: ${e.message}")
            }
        }
    }

    private fun toast(msg: String) =
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
}

/** A card row, or a section header when [header] is set. */
data class ReportRow(
    val title: String = "",
    val subtitle: String = "",
    val badge: String? = null,
    val badgeColor: Int = GRAY,
    val header: String? = null
)

class ReportAdapter : RecyclerView.Adapter<RecyclerView.ViewHolder>() {

    private var items: List<ReportRow> = emptyList()

    fun submit(newItems: List<ReportRow>) {
        items = newItems
        notifyDataSetChanged()
    }

    class RowVH(view: View) : RecyclerView.ViewHolder(view) {
        val title: TextView = view.findViewById(R.id.rowTitle)
        val subtitle: TextView = view.findViewById(R.id.rowSubtitle)
        val badge: TextView = view.findViewById(R.id.rowBadge)
    }

    class HeaderVH(view: View) : RecyclerView.ViewHolder(view) {
        val text = view as TextView
    }

    override fun getItemViewType(position: Int) =
        if (items[position].header != null) 1 else 0

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): RecyclerView.ViewHolder {
        val inflater = LayoutInflater.from(parent.context)
        return if (viewType == 1)
            HeaderVH(inflater.inflate(R.layout.item_report_header, parent, false))
        else
            RowVH(inflater.inflate(R.layout.item_report_row, parent, false))
    }

    override fun onBindViewHolder(holder: RecyclerView.ViewHolder, position: Int) {
        val item = items[position]
        if (holder is HeaderVH) {
            holder.text.text = item.header
            return
        }
        val vh = holder as RowVH
        vh.title.text = item.title
        vh.subtitle.text = item.subtitle
        if (item.badge == null) {
            vh.badge.visibility = View.GONE
        } else {
            vh.badge.visibility = View.VISIBLE
            vh.badge.text = item.badge
            vh.badge.backgroundTintList = ColorStateList.valueOf(item.badgeColor)
        }
    }

    override fun getItemCount() = items.size
}
