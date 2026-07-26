package com.nycfood.explorer

import android.content.Intent
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** One row of the results list, whichever query produced it. */
data class ResultRow(val camis: Long, val dba: String, val subtitle: String)

class MainActivity : AppCompatActivity() {

    private val adapter = ResultAdapter { row ->
        startActivity(
            Intent(this, RestaurantActivity::class.java)
                .putExtra("camis", row.camis)
                .putExtra("name", row.dba)
        )
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        supportActionBar?.setDisplayHomeAsUpEnabled(true)

        val input = findViewById<EditText>(R.id.searchInput)
        val list = findViewById<RecyclerView>(R.id.resultsList)
        val backButton = findViewById<Button>(R.id.backButton)
        val filtersToggle = findViewById<TextView>(R.id.filtersToggle)
        val filtersPanel = findViewById<View>(R.id.filtersPanel)
        val streetInput = findViewById<EditText>(R.id.streetInput)
        val cuisineInput = findViewById<EditText>(R.id.cuisineInput)
        val maxScoreInput = findViewById<EditText>(R.id.maxScoreInput)
        val boroSpinner = findViewById<Spinner>(R.id.boroSpinner)
        val gradeSpinner = findViewById<Spinner>(R.id.gradeSpinner)

        list.layoutManager = LinearLayoutManager(this)
        list.adapter = adapter

        boroSpinner.adapter = ArrayAdapter.createFromResource(
            this, R.array.boro_options, android.R.layout.simple_spinner_dropdown_item)
        gradeSpinner.adapter = ArrayAdapter.createFromResource(
            this, R.array.grade_options, android.R.layout.simple_spinner_dropdown_item)

        filtersToggle.setOnClickListener {
            val showing = filtersPanel.visibility == View.VISIBLE
            filtersPanel.visibility = if (showing) View.GONE else View.VISIBLE
            filtersToggle.text = if (showing) "▸ Filters" else "▾ Filters"
        }

        // position 0 of each spinner is the "Any ..." entry, i.e. no filter
        fun spinnerValue(spinner: Spinner) =
            if (spinner.selectedItemPosition == 0) null
            else spinner.selectedItem.toString()

        fun textValue(field: EditText) = field.text.toString().trim().ifEmpty { null }

        fun clearSearch() {
            adapter.submit(emptyList())
            input.text.clear()
            backButton.visibility = View.GONE
        }

        findViewById<Button>(R.id.searchButton).setOnClickListener {
            val street = textValue(streetInput)
            val cuisine = textValue(cuisineInput)
            val maxScore = textValue(maxScoreInput)
            val boro = spinnerValue(boroSpinner)
            val grade = spinnerValue(gradeSpinner)
            val hasFilters = listOfNotNull(street, cuisine, maxScore, boro, grade).isNotEmpty()
            val name = input.text.toString().trim()

            if (!hasFilters && name.isEmpty()) {
                toast("Enter a name or set a filter")
                return@setOnClickListener
            }

            lifecycleScope.launch {
                try {
                    val rows = withContext(Dispatchers.IO) {
                        if (hasFilters)
                            Api.service.find(street, boro, cuisine, grade, maxScore)
                                .map { it.toRow() }
                        else
                            Api.service.search(name).map { it.toRow() }
                    }
                    adapter.submit(rows)
                    backButton.visibility = if (rows.isEmpty()) View.GONE else View.VISIBLE
                    if (rows.isEmpty()) toast("No restaurants found")
                } catch (e: Exception) {
                    toast("Connection error: is the API running? (${e.message})")
                }
            }
        }

        backButton.setOnClickListener { clearSearch() }

        // System back gesture: first clear the results, only then exit the app
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (adapter.itemCount > 0) clearSearch() else finish()
            }
        })

        findViewById<Button>(R.id.statsButton).setOnClickListener {
            startActivity(Intent(this, StatsActivity::class.java))
        }
    }

    override fun onSupportNavigateUp(): Boolean {
        finish()  // return to the home page
        return true
    }

    private fun toast(msg: String) =
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
}

private fun RestaurantHit.toRow() =
    ResultRow(camis, dba, listOfNotNull(boro, cuisine).joinToString(" · "))

private fun FindResult.toRow(): ResultRow {
    val where = listOfNotNull(street, boro, cuisine).joinToString(" · ")
    val latest = "grade ${grade ?: "-"}, score ${score?.toString() ?: "-"}"
    return ResultRow(camis, dba, "$where\n$latest")
}

class ResultAdapter(
    private val onClick: (ResultRow) -> Unit
) : RecyclerView.Adapter<ResultAdapter.VH>() {

    private var items: List<ResultRow> = emptyList()

    fun submit(newItems: List<ResultRow>) {
        items = newItems
        notifyDataSetChanged()
    }

    class VH(view: View) : RecyclerView.ViewHolder(view) {
        val title: TextView = view.findViewById(R.id.itemTitle)
        val subtitle: TextView = view.findViewById(R.id.itemSubtitle)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context)
            .inflate(R.layout.item_two_lines, parent, false)
        return VH(v)
    }

    override fun onBindViewHolder(holder: VH, position: Int) {
        val item = items[position]
        holder.title.text = item.dba
        holder.subtitle.text = item.subtitle
        holder.itemView.setOnClickListener { onClick(item) }
    }

    override fun getItemCount() = items.size
}
